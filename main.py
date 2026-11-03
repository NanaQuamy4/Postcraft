# ============================================================
#  DESIGN AGENT v2.0 — Main Entry Point (Secured)
# ============================================================

import os
import sys
import time
import threading
import logging
sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from config import DATABASE_PATH, LOG_PATH, WATCH_FOLDER
from core.security import setup_secure_logging, run_startup_checks
from core.tracker import init_db
from core.watcher import start_watcher
from core.telegram_bot import start_bot
from core.meta_poster import ensure_token_fresh

logger = logging.getLogger(__name__)

TOKEN_CHECK_INTERVAL_SECONDS = 24 * 60 * 60  # once a day


def _token_refresh_loop():
    """Background loop: keep the Facebook page token refreshed before it expires."""
    while True:
        time.sleep(TOKEN_CHECK_INTERVAL_SECONDS)
        try:
            ensure_token_fresh()
        except Exception as e:
            logger.warning("Scheduled token refresh check failed: %s", e)


def main():
    # 1. Setup secure logging first — redacts secrets from all logs
    setup_secure_logging(LOG_PATH)

    print("=" * 50)
    print("  🎨 WILLIAMS DESIGN AGENT v2.0")
    print("  AI-Powered Social Media Assistant")
    print("=" * 50)

    # 2. Run startup security checks
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    ok = run_startup_checks(env_path, WATCH_FOLDER)
    if not ok:
        print("❌ Critical security issues found. Please fix them and restart.")
        sys.exit(1)

    # 3. Initialise database
    init_db()

    # 3b. Check Facebook token health and refresh proactively if needed,
    #     then keep checking once a day in the background so posting
    #     never fails silently due to an expired session token.
    try:
        ensure_token_fresh()
    except Exception as e:
        logger.warning("Startup token health check failed: %s", e)
    threading.Thread(target=_token_refresh_loop, daemon=True).start()

    # 4. Start Telegram bot
    chat_id = start_bot()
    if chat_id:
        print(f"📱 Telegram bot connected.")
    else:
        print("⚠️  Telegram not configured — running without notifications")

    # 5. Start folder watcher
    start_watcher(telegram_chat_id=chat_id)


if __name__ == "__main__":
    main()
