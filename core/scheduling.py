# ============================================================
#  POSTCRAFT — Posting time suggestions
#  When should the next post go out? Waits for the previous
#  post to finish getting reach, then picks the best slot from
#  your own results (core/insights.get_smart_slot).
#  Times are this computer's local time.
# ============================================================

import logging
import sqlite3
from datetime import datetime, timedelta

from config import DATABASE_PATH
from core.insights import get_smart_slot

logger = logging.getLogger(__name__)

MIN_WAIT_H = 24     # leave at least a day between posts
ENGAGE_WAIT = 48    # a post younger than this is still getting reach


def get_last_posted_time() -> datetime | None:
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            row = conn.execute(
                "SELECT MAX(COALESCE(posted_instagram, posted_facebook)) FROM projects "
                "WHERE posted_instagram IS NOT NULL OR posted_facebook IS NOT NULL"
            ).fetchone()
        if row and row[0]:
            return datetime.fromisoformat(row[0])
    except Exception as e:
        logger.debug("Last post lookup failed: %s", e)
    return None


def is_previous_post_still_hot() -> bool:
    last = get_last_posted_time()
    return bool(last) and (datetime.now() - last).total_seconds() / 3600 < ENGAGE_WAIT


def suggest_slot() -> dict:
    """The next good time to post, and a plain explanation of why."""
    last = get_last_posted_time()
    now = datetime.now()
    hot = is_previous_post_still_hot()
    wait = ENGAGE_WAIT if hot else MIN_WAIT_H
    earliest = max(now, last + timedelta(hours=wait)) if last else now
    slot, why = get_smart_slot(earliest)

    if not last:
        context = "Postcraft hasn't posted anything yet, so there's no earlier post to wait for."
    elif hot:
        hours = (now - last).total_seconds() / 3600
        context = f"Your last post went out {hours:.0f} hours ago and is still getting reach, so this waits for it."
    else:
        context = "Your last post has finished getting reach."
    return {"time": slot, "why": why, "context": context}


def next_best_slot() -> datetime:
    return suggest_slot()["time"]


def nice_time(when: datetime) -> str:
    """e.g. 'Tuesday 4 Nov at 7:00 PM' (local time)."""
    return when.strftime("%A %d %b at %I:%M %p").replace(" 0", " ")


def utc_offset_label() -> str:
    """This computer's offset from UTC, e.g. 'UTC+0' or 'UTC+5:30'."""
    offset = datetime.now().astimezone().utcoffset() or timedelta(0)
    minutes = int(offset.total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    h, m = divmod(abs(minutes), 60)
    return f"UTC{sign}{h}" + (f":{m:02d}" if m else "")


def local_time_rule() -> str:
    """Prompt line so the AI converts times with the real offset instead of guessing it."""
    label = utc_offset_label()
    same = " (local time is the same as UTC)" if label == "UTC+0" else ""
    return (f"LOCAL TIME: the brand's local time is {label}{same}. When you give a local time, "
            f"convert from UTC using exactly this offset. Never guess a country's time zone.")
