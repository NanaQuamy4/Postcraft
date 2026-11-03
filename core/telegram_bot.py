# ============================================================
#  DESIGN AGENT — Telegram Bot (Secured)
#  - Authenticates every update to YOUR chat ID only
#  - Rate limits all outbound messages
#  - Sanitises all text before sending
#  - Never logs tokens or secrets
# ============================================================

import logging
import json
import os
import threading
import time
import requests
from datetime import datetime, timedelta
import sqlite3

from config import DATABASE_PATH
from core.security import (
    Secrets, sanitise_text, verify_telegram_chat,
    get_limiter, SecureFormatter
)

logger = logging.getLogger(__name__)


def _get_token() -> str:
    return Secrets.get("TELEGRAM_BOT_TOKEN")

def _api_url(method: str) -> str:
    return f"https://api.telegram.org/bot{_get_token()}/{method}"


# ─────────────────────────────────────────────────────────────
#  CORE API HELPERS
# ─────────────────────────────────────────────────────────────

def _post(method: str, payload: dict) -> dict:
    limiter = get_limiter("telegram")
    if not limiter.is_allowed():
        logger.warning("Telegram rate limit reached")
        return {}
    try:
        r = requests.post(_api_url(method), json=payload, timeout=15)
        data = r.json()
        if not data.get("ok", False):
            logger.warning(
                "Telegram API rejected %s: %s",
                method, data.get("description", data)
            )
        return data
    except Exception as e:
        logger.warning("Telegram API error (%s): %s", method, e)
        return {}


def send_message(chat_id: int, text: str, reply_markup=None, parse_mode: str = "Markdown") -> dict:
    # Truncate to Telegram's 4096 char limit
    text = text[:4096]
    payload = {"chat_id": chat_id, "text": text, "parse_mode": parse_mode}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    result = _post("sendMessage", payload)

    # If Markdown parsing broke (common with AI-generated captions containing
    # stray _ * ` [ characters), retry once as plain text so the message
    # still gets delivered instead of silently disappearing.
    if not result.get("ok", False) and parse_mode:
        logger.info("Retrying Telegram message as plain text after Markdown parse failure")
        payload["parse_mode"] = None
        payload.pop("parse_mode", None)
        result = _post("sendMessage", payload)

    return result


def send_photo(chat_id: int, photo_path: str, caption: str = "", reply_markup=None) -> dict:
    try:
        with open(photo_path, "rb") as f:
            data = {"chat_id": chat_id, "caption": caption[:1024], "parse_mode": "Markdown"}
            if reply_markup:
                data["reply_markup"] = json.dumps(reply_markup)
            r = requests.post(
                _api_url("sendPhoto"),
                files={"photo": f},
                data=data,
                timeout=20
            )
            result = r.json()
        if not result.get("ok", False):
            logger.warning("Telegram sendPhoto rejected: %s", result.get("description", result))
            # Retry once as plain text caption (drop Markdown parsing)
            data.pop("parse_mode", None)
            with open(photo_path, "rb") as f:
                r = requests.post(
                    _api_url("sendPhoto"),
                    files={"photo": f},
                    data=data,
                    timeout=20
                )
                result = r.json()
        return result
    except Exception as e:
        logger.warning("Could not send photo: %s", e)
        return {}


def answer_callback(callback_id: str, text: str = "✅") -> None:
    _post("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:200]})


def edit_message_text(chat_id: int, message_id: int, text: str, reply_markup=None) -> None:
    payload = {
        "chat_id":    chat_id,
        "message_id": message_id,
        "text":       text[:4096],
        "parse_mode": "Markdown"
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    _post("editMessageText", payload)


# ─────────────────────────────────────────────────────────────
#  CHAT ID DISCOVERY & PERSISTENCE
# ─────────────────────────────────────────────────────────────

def get_chat_id() -> int | None:
    saved = Secrets.get("TELEGRAM_CHAT_ID")
    if saved:
        try:
            return int(saved)
        except ValueError:
            pass
    cid_file = os.path.join(os.path.dirname(DATABASE_PATH), "telegram_chat_id.txt")
    if os.path.exists(cid_file):
        try:
            return int(open(cid_file, encoding="utf-8").read().strip())
        except Exception:
            pass
    return None


def save_chat_id(chat_id: int) -> None:
    cid_file = os.path.join(os.path.dirname(DATABASE_PATH), "telegram_chat_id.txt")
    os.makedirs(os.path.dirname(cid_file), exist_ok=True)
    with open(cid_file, "w", encoding="utf-8") as f:
        f.write(str(chat_id))
    logger.info("Chat ID saved")


def discover_chat_id(timeout: int = 120) -> int | None:
    print("\n📱 Open Telegram, find your bot and send /start")
    print(f"   Waiting up to {timeout} seconds...\n")
    last_update = 0
    deadline = time.time() + timeout
    token = _get_token()
    if not token:
        print("❌ No TELEGRAM_BOT_TOKEN set")
        return None

    while time.time() < deadline:
        try:
            r = requests.get(
                f"https://api.telegram.org/bot{token}/getUpdates",
                params={"offset": last_update + 1, "timeout": 10},
                timeout=15
            )
            updates = r.json().get("result", [])
            for upd in updates:
                last_update = upd["update_id"]
                msg = upd.get("message", {})
                if msg.get("text", "").startswith("/start"):
                    chat_id = msg["chat"]["id"]
                    save_chat_id(chat_id)
                    send_message(chat_id,
                        "✅ *Design Agent connected!*\n\n"
                        "I'll notify you here whenever new designs are ready to post. 🎨"
                    )
                    print(f"✅ Connected! Chat ID: {chat_id}")
                    return chat_id
        except Exception as e:
            logger.debug("getUpdates error: %s", e)
        time.sleep(1)

    print("⚠️  Timeout — send /start to your bot and restart.")
    return None


# ─────────────────────────────────────────────────────────────
#  SMART SCHEDULING — real-time analysis, not a fixed slot
#  (core.insights pulls your own posts' reach/engagement + live
#  Instagram "followers online" data; falls back to Tue/Wed/Thu
#  7PM only if there isn't enough data yet)
# ─────────────────────────────────────────────────────────────

from core.insights import get_smart_slot

MIN_WAIT_H = 24
ENGAGE_WAIT = 48


def get_last_posted_time() -> datetime | None:
    try:
        conn   = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(posted_instagram) FROM projects WHERE posted_instagram IS NOT NULL")
        row = cursor.fetchone()
        conn.close()
        if row and row[0]:
            return datetime.fromisoformat(row[0])
    except Exception:
        pass
    return None


def is_previous_post_still_hot() -> bool:
    last = get_last_posted_time()
    if not last:
        return False
    return (datetime.now() - last).total_seconds() / 3600 < ENGAGE_WAIT


def next_best_slot() -> datetime:
    last = get_last_posted_time()
    now  = datetime.now()
    wait = ENGAGE_WAIT if is_previous_post_still_hot() else MIN_WAIT_H
    earliest = (last + timedelta(hours=wait)) if last else now
    slot, _reason = get_smart_slot(earliest)
    return slot


def schedule_reason() -> str:
    last = get_last_posted_time()
    now  = datetime.now()
    wait = ENGAGE_WAIT if is_previous_post_still_hot() else MIN_WAIT_H
    earliest = (last + timedelta(hours=wait)) if last else now
    slot, why = get_smart_slot(earliest)
    slot_str = slot.strftime("%A %d %b at %I:%M %p")
    if not last:
        return f"First post — next best slot: *{slot_str} WAT*\n_({why})_"
    hours_ago = (now - last).total_seconds() / 3600
    if is_previous_post_still_hot():
        return (
            f"⏳ Last post was {hours_ago:.0f}h ago — still in engagement window.\n"
            f"📅 Suggested: *{slot_str} WAT*\n_({why})_"
        )
    return f"📅 Last post settled. Next best: *{slot_str} WAT*\n_({why})_"


# ─────────────────────────────────────────────────────────────
#  PROJECT NOTIFICATION
# ─────────────────────────────────────────────────────────────

def notify_project_ready(project_id, project_name, project_type,
                          ordered_designs, order_labels, asset_types,
                          group_caption, chat_id=None):
    if not chat_id:
        chat_id = get_chat_id()
    if not chat_id:
        logger.warning("No Telegram chat_id — skipping notification")
        return

    slot   = next_best_slot()
    reason = schedule_reason()
    gc     = group_caption or {}
    n      = len(ordered_designs)

    slide_list = "\n".join(
        f"  {i+1}. `{sanitise_text(ordered_designs[i].get('file_name','?'), 60)}` "
        f"— {asset_types[i].replace('_',' ').title()}"
        for i in range(n)
    )

    ig_cap  = sanitise_text(gc.get("project_caption_instagram", "—"), 300)
    tt_cap  = sanitise_text(gc.get("project_caption_tiktok",    "—"), 200)
    fb_cap  = sanitise_text(gc.get("project_caption_facebook",  "—"), 300)
    ig_hash = sanitise_text(gc.get("project_hashtags_instagram", ""), 200)
    tt_hash = sanitise_text(gc.get("project_hashtags_tiktok",   ""), 150)
    story   = sanitise_text(gc.get("project_story_idea",        "—"), 150)
    overlay = sanitise_text(gc.get("project_carousel_intro_text",""), 80)
    tags    = ", ".join(gc.get("project_suggested_tags", []))
    repurpose = gc.get("project_repurpose_plan", [])
    repurpose_text = "\n".join(f"  {i+1}. {sanitise_text(r, 120)}" for i, r in enumerate(repurpose))

    text = (
        f"🎨 *NEW PROJECT READY — {sanitise_text(project_name, 80)}*\n"
        f"{'━'*35}\n"
        f"📋 *{n} slides* | `{project_type}`\n\n"
        f"*📌 CAROUSEL ORDER:*\n{slide_list}\n\n"
        f"*🖼️ Slide 1 overlay:* _{overlay}_\n\n"
        f"*📱 INSTAGRAM:*\n"
        f"🪝 _{sanitise_text(gc.get('project_hook_instagram',''), 100)}_\n"
        f"{ig_cap}\n`{ig_hash}`\n\n"
        f"*🎵 TIKTOK:*\n"
        f"🪝 _{sanitise_text(gc.get('project_hook_tiktok',''), 100)}_\n"
        f"{tt_cap}\n`{tt_hash}`\n\n"
        f"*📘 FACEBOOK:*\n{fb_cap}\n\n"
        f"*🏷️ Tags:* {sanitise_text(tags, 150)}\n"
        f"*📖 Story:* {story}\n\n"
        f"*♻️ REPURPOSE:*\n{repurpose_text}\n\n"
        f"{'━'*35}\n"
        f"*⏰ SMART SCHEDULE:*\n{reason}"
    )

    slot_str = slot.strftime("%Y-%m-%d %H:%M")
    keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ APPROVE & SCHEDULE", "callback_data": f"approve|{project_id}|{slot_str}"},
                {"text": "⏰ PICK TIME",          "callback_data": f"reschedule|{project_id}"},
            ],
            [
                {"text": "✏️ EDIT CAPTION",       "callback_data": f"edit|{project_id}"},
                {"text": "❌ REJECT",              "callback_data": f"reject|{project_id}"},
            ],
            [
                {"text": "📊 CHECK LAST POST",    "callback_data": f"lastpost|{project_id}"},
            ],
        ]
    }

    first_design = ordered_designs[0] if ordered_designs else {}
    first_path   = first_design.get("file_path", "")
    if first_path and os.path.exists(first_path):
        send_photo(chat_id, first_path, caption=f"👆 *Slide 1 preview* — {sanitise_text(project_name, 60)}")

    send_message(chat_id, text, reply_markup=keyboard)
    logger.info("Telegram notification sent for project: %s", project_id)


# ─────────────────────────────────────────────────────────────
#  CALLBACK HANDLER
# ─────────────────────────────────────────────────────────────

def handle_callbacks(chat_id: int):
    """Poll Telegram for button presses. Runs in background thread."""
    last_update = 0
    editing     = {}
    token       = _get_token()

    logger.info("Telegram callback listener started")

    while True:
        try:
            r = requests.get(
                f"https://api.telegram.org/bot{token}/getUpdates",
                params={"offset": last_update + 1, "timeout": 30},
                timeout=40
            )
            updates = r.json().get("result", [])

            for upd in updates:
                last_update = upd["update_id"]

                # ── SECURITY: reject any message not from our chat ──
                if not verify_telegram_chat(upd, chat_id):
                    logger.warning("Rejected update from unauthorized chat")
                    continue

                cb  = upd.get("callback_query")
                msg = upd.get("message", {})

                if cb:
                    _handle_button(cb, chat_id, editing)
                elif msg:
                    _handle_text(msg, chat_id, editing)

        except Exception as e:
            logger.debug("Callback poll error: %s", e)
            time.sleep(5)


def _handle_button(cb: dict, chat_id: int, editing: dict):
    answer_callback(cb["id"])
    data    = cb.get("data", "")
    msg_id  = cb["message"]["message_id"]

    # Validate callback data format to prevent injection
    if not re.match(r'^[a-z]+\|\d+(\|[\d\- :]+)?$', data):
        logger.warning("Invalid callback data format rejected: %s", data[:50])
        return

    parts  = data.split("|")
    action = parts[0]
    try:
        proj_id = int(parts[1]) if len(parts) > 1 else None
    except ValueError:
        return

    if action == "approve":
        slot_str = parts[2] if len(parts) > 2 else ""
        _approve_project(proj_id, slot_str, chat_id, msg_id)
    elif action == "reschedule":
        send_message(chat_id,
            f"⏰ *Reschedule Project {proj_id}*\n\n"
            "Reply with your preferred time:\n`YYYY-MM-DD HH:MM`\n\nExample: `2026-06-15 19:00`"
        )
        editing[proj_id] = "awaiting_time"
    elif action == "edit":
        send_message(chat_id,
            f"✏️ *Edit caption for Project {proj_id}*\n\n"
            "Reply with the new Instagram caption."
        )
        editing[proj_id] = "awaiting_caption"
    elif action == "reject":
        _reject_project(proj_id, chat_id, msg_id)
    elif action == "lastpost":
        _show_last_post_stats(chat_id)


def _handle_text(msg: dict, chat_id: int, editing: dict):
    text = sanitise_text(msg.get("text", ""), 2200).strip()
    if text.startswith("/"):
        return
    for proj_id, state in list(editing.items()):
        if state == "awaiting_caption":
            _save_edited_caption(proj_id, text, chat_id)
            del editing[proj_id]
            return
        elif state == "awaiting_time":
            try:
                slot = datetime.strptime(text, "%Y-%m-%d %H:%M")
                _approve_project(proj_id, slot.strftime("%Y-%m-%d %H:%M"), chat_id, None)
                del editing[proj_id]
            except ValueError:
                send_message(chat_id, "⚠️ Invalid format. Use: `YYYY-MM-DD HH:MM`")
            return


def _approve_project(proj_id: int, slot_str: str, chat_id: int, msg_id):
    try:
        slot = datetime.strptime(slot_str, "%Y-%m-%d %H:%M")
    except Exception:
        slot = next_best_slot()

    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.execute(
            "UPDATE projects SET status = 'approved', scheduled_time = ? WHERE id = ?",
            (slot.isoformat(), proj_id)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.warning("Could not update project status: %s", e)

    slot_nice = slot.strftime("%A %d %b at %I:%M %p")
    now = datetime.now()

    if slot <= now:
        send_message(chat_id, f"✅ *Project {proj_id} APPROVED!*\n\n🚀 Posting now...")
        threading.Thread(target=_execute_post, args=(proj_id, chat_id), daemon=True).start()
    else:
        send_message(chat_id,
            f"✅ *Project {proj_id} APPROVED!*\n\n"
            f"📅 Scheduled: *{slot_nice} WAT*\n"
            f"I'll check the previous post before going live."
        )
        delay = (slot - now).total_seconds()
        threading.Timer(delay, _execute_post, args=(proj_id, chat_id)).start()

    if msg_id:
        edit_message_text(chat_id, msg_id, f"✅ *APPROVED — {slot_nice} WAT*")
    logger.info("Project %s approved, scheduled for %s", proj_id, slot)


def _execute_post(proj_id: int, chat_id: int):
    try:
        send_message(chat_id, f"🚀 *Posting Project {proj_id}...*")
        from core.meta_poster import post_project
        results = post_project(proj_id)
        fb = results.get("facebook")
        fb_fallback = results.get("facebook_fallback")
        ig = results.get("instagram")
        lines = []
        if fb and fb_fallback:
            lines.append("✅ Facebook posted (main image only — carousel needs App Review)")
        elif fb:
            lines.append("✅ Facebook posted!")
        else:
            lines.append("❌ Facebook failed")
        if ig:
            lines.append("✅ Instagram posted!")
        elif ig is None:
            lines.append("⚠️ Instagram skipped")
        else:
            lines.append("❌ Instagram failed")
        send_message(chat_id,
            f"📊 *Post Results — Project {proj_id}*\n\n" + "\n".join(lines)
        )
    except Exception as e:
        logger.error("Post execution error: %s", e)
        send_message(chat_id, f"❌ *Posting failed for Project {proj_id}*")


def _reject_project(proj_id: int, chat_id: int, msg_id):
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.execute("UPDATE projects SET status = 'rejected' WHERE id = ?", (proj_id,))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.warning("Could not reject project: %s", e)
    send_message(chat_id, f"❌ *Project {proj_id} rejected.*")
    if msg_id:
        edit_message_text(chat_id, msg_id, f"❌ *REJECTED — Project {proj_id}*")


def _save_edited_caption(proj_id: int, new_caption: str, chat_id: int):
    caption = sanitise_text(new_caption, 2200)
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.execute(
            "UPDATE projects SET caption_instagram = ? WHERE id = ?",
            (caption, proj_id)
        )
        conn.commit()
        conn.close()
        send_message(chat_id,
            f"✅ *Caption updated for Project {proj_id}!*\n\n_{caption[:200]}_"
        )
    except Exception as e:
        send_message(chat_id, f"⚠️ Could not save caption.")


def _show_last_post_stats(chat_id: int):
    last = get_last_posted_time()
    if not last:
        send_message(chat_id, "📊 No posts yet — clear to post!")
        return
    hours_ago = (datetime.now() - last).total_seconds() / 3600
    hot       = is_previous_post_still_hot()
    slot      = next_best_slot()
    status    = "🔥 Still active" if hot else "✅ Settled — safe to post next"
    send_message(chat_id,
        f"📊 *Last Post Status*\n\n"
        f"⏱️ Posted: *{hours_ago:.0f}h ago*\n"
        f"Status: {status}\n\n"
        f"📅 Next slot: *{slot.strftime('%A %d %b at %I:%M %p')} WAT*"
    )


# ─────────────────────────────────────────────────────────────
#  STARTUP
# ─────────────────────────────────────────────────────────────

def start_bot(chat_id: int = None) -> int | None:
    token = _get_token()
    if not token:
        logger.warning("No TELEGRAM_BOT_TOKEN — notifications disabled")
        return None
    if not chat_id:
        chat_id = get_chat_id()
    if not chat_id:
        chat_id = discover_chat_id()
    if not chat_id:
        return None
    t = threading.Thread(target=handle_callbacks, args=(chat_id,), daemon=True)
    t.start()
    logger.info("Telegram bot running (chat authenticated)")
    return chat_id


# Import re at module level
import re
