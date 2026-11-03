# ============================================================
#  POSTCRAFT — Scheduler
#  Posts approved projects when they're due. The schedule lives
#  in the database, so restarting Postcraft never loses a post.
# ============================================================

import logging
import threading
from datetime import datetime

from core import projects

logger = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 30

_wake = threading.Event()
_post_lock = threading.Lock()   # one post at a time
_started = False


def _post(project_id: int) -> None:
    from core.meta_poster import post_project
    with _post_lock:
        logger.info("Posting project %s", project_id)
        try:
            results = post_project(project_id)
        except Exception as e:
            logger.exception("Posting project %s crashed", project_id)
            results = {"error": f"Posting stopped with an error: {e}"}
        project = projects.finish_post(project_id, results)
    _tell_telegram(project)


def _tell_telegram(project: dict) -> None:
    try:
        from core import settings
        if not settings.is_set("TELEGRAM_BOT_TOKEN"):
            return
        from core.telegram_bot import notify_post_result
        notify_post_result(project)
    except Exception as e:
        logger.warning("Couldn't send the posting result to Telegram: %s", e)


def run_due() -> list[int]:
    """Post everything that's due now. Returns the project IDs posted."""
    due = projects.claim_due()
    for project_id in due:
        _post(project_id)
    return due


def _loop() -> None:
    projects.recover_interrupted()
    while True:
        try:
            run_due()
        except Exception:
            logger.exception("Scheduler check failed")
        _wake.wait(CHECK_EVERY_SECONDS)
        _wake.clear()


def start() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, name="scheduler", daemon=True).start()
    logger.info("Scheduler running (checks every %ss)", CHECK_EVERY_SECONDS)


def post_now(project_id: int) -> dict:
    """Approve for right now and wake the scheduler instead of waiting for the next check."""
    project = projects.approve(project_id, datetime.now())
    _wake.set()
    return project
