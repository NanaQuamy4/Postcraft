# ============================================================
#  POSTCRAFT — Telegram alerts (optional, secured)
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
from datetime import datetime

from config import DATABASE_PATH
from core.scheduling import nice_time, suggest_slot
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
    Secrets.set("TELEGRAM_CHAT_ID", str(chat_id))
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
#  ALERTS
#  Postcraft is where projects are reviewed. Telegram is optional:
#  a short alert with Approve / Reject for when you're away from
#  your computer, and a message when something is posted.
# ─────────────────────────────────────────────────────────────

AWAY_HINT = "Edit captions or pick another time in Postcraft on your computer."


def notify_project_ready(project_id, project_name, project_type,
                          ordered_designs, order_labels, asset_types,
                          group_caption, chat_id=None):
    if not chat_id:
        chat_id = get_chat_id()
    if not chat_id:
        logger.warning("No Telegram chat_id — skipping notification")
        return

    suggestion = suggest_slot()
    slot = suggestion["time"]
    gc = group_caption or {}
    n = len(ordered_designs)
    caption = sanitise_text(gc.get("project_caption_instagram") or gc.get("project_caption_facebook") or "", 400)

    text = (
        f"🎨 *Ready to review: {sanitise_text(project_name, 80)}*\n"
        f"{n} {'slide' if n == 1 else 'slides'}\n\n"
        f"{caption}\n\n"
        f"⏰ Suggested: *{nice_time(slot)}*\n"
        f"_{sanitise_text(suggestion['context'], 200)}_\n\n"
        f"{AWAY_HINT}"
    )
    keyboard = {"inline_keyboard": [[
        {"text": f"✅ Approve for {slot.strftime('%a %H:%M')}",
         "callback_data": f"approve|{project_id}|{slot.strftime('%Y-%m-%d %H:%M')}"},
        {"text": "❌ Reject", "callback_data": f"reject|{project_id}"},
    ]]}

    first_path = (ordered_designs[0] if ordered_designs else {}).get("file_path", "")
    if first_path and os.path.exists(first_path):
        send_photo(chat_id, first_path, caption=f"👆 Slide 1 — {sanitise_text(project_name, 60)}")
    send_message(chat_id, text, reply_markup=keyboard)
    logger.info("Telegram notification sent for project: %s", project_id)


def notify_post_result(project: dict, chat_id=None) -> None:
    """Called by the scheduler after a project is posted (or fails)."""
    chat_id = chat_id or get_chat_id()
    if not chat_id:
        return
    name = sanitise_text(project["name"], 80)
    done = [p.title() for p in ("facebook", "instagram") if project.get(f"posted_{p}")]
    if project["status"] == "posted":
        text = f"✅ *Posted: {name}*\n" + " and ".join(done)
        if project.get("post_error"):
            text += f"\n⚠️ {sanitise_text(project['post_error'], 300)}"
    else:
        text = f"❌ *Couldn't post: {name}*\n{sanitise_text(project.get('post_error') or '', 300)}\n\n{AWAY_HINT}"
    send_message(chat_id, text)


# ─────────────────────────────────────────────────────────────
#  CALLBACK HANDLER
# ─────────────────────────────────────────────────────────────

def handle_callbacks(chat_id: int):
    """Poll Telegram for button presses. Runs in background thread."""
    last_update = 0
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
                    _handle_button(cb, chat_id)
                elif msg and not (msg.get("text") or "").startswith("/"):
                    send_message(chat_id, AWAY_HINT)

        except Exception as e:
            logger.debug("Callback poll error: %s", e)
            time.sleep(5)


def _handle_button(cb: dict, chat_id: int):
    from core import projects

    answer_callback(cb["id"])
    data   = cb.get("data", "")
    msg_id = cb["message"]["message_id"]

    # Validate callback data format to prevent injection
    if not re.match(r'^[a-z]+\|\d+(\|[\d\- :]+)?$', data):
        logger.warning("Invalid callback data format rejected: %s", data[:50])
        return

    parts  = data.split("|")
    action = parts[0]
    proj_id = int(parts[1])

    try:
        if action == "approve":
            try:
                slot = datetime.strptime(parts[2], "%Y-%m-%d %H:%M")
            except (IndexError, ValueError):
                slot = None
            project = projects.approve(proj_id, slot)
            when = datetime.fromisoformat(project["scheduled_time"])
            status = "Posting now" if when <= datetime.now() else f"Scheduled for {nice_time(when)}"
            edit_message_text(chat_id, msg_id, f"✅ *{sanitise_text(project['name'], 80)}*\n{status}")
        elif action == "reject":
            project = projects.reject(proj_id)
            edit_message_text(chat_id, msg_id, f"❌ *Rejected: {sanitise_text(project['name'], 80)}*")
        else:
            # Buttons from older alerts (pick time, edit caption, last post)
            send_message(chat_id, AWAY_HINT)
    except projects.ProjectError as e:
        send_message(chat_id, f"⚠️ {e}")


# ─────────────────────────────────────────────────────────────
#  STARTUP
# ─────────────────────────────────────────────────────────────

_start_lock = threading.Lock()
_listening = False


def start_bot(chat_id: int = None) -> int | None:
    """Link to the chat (waits for /start the first time) and listen for buttons.
    Safe to call again, e.g. when a token is saved in Settings: it only starts once."""
    global _listening
    if not _start_lock.acquire(blocking=False):
        return get_chat_id()  # already starting, e.g. waiting for /start
    try:
        if _listening:
            return get_chat_id()
        return _start_bot(chat_id)
    finally:
        _start_lock.release()


def _start_bot(chat_id: int = None) -> int | None:
    global _listening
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
    _listening = True
    logger.info("Telegram bot running (chat authenticated)")
    return chat_id


# Import re at module level
import re
