# ============================================================
#  POSTCRAFT — Main Entry Point
#  Starts the engine in the background and the interface in
#  your browser at http://127.0.0.1:8765
# ============================================================

import os
import socket
import sys
import threading
import time
import logging
import webbrowser
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn

from config import LOG_PATH
from core import settings
from core.security import setup_secure_logging, run_startup_checks
from core.tracker import init_db
from core.watcher import start_watcher
from core.telegram_bot import start_bot
from core.meta_poster import ensure_token_fresh

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"   # this computer only
PORT = int(os.getenv("POSTCRAFT_PORT", "8765"))
TOKEN_CHECK_INTERVAL_SECONDS = 24 * 60 * 60  # once a day

_engine = {"observer": None}


def _token_refresh_loop():
    """Background loop: keep the Facebook page token refreshed before it expires."""
    while True:
        time.sleep(TOKEN_CHECK_INTERVAL_SECONDS)
        try:
            ensure_token_fresh()
        except Exception as e:
            logger.warning("Scheduled token refresh check failed: %s", e)


def _start_engine():
    """Token check, Telegram and the folder watcher. Runs in the background
    so the interface opens straight away, even if a step is slow."""
    if settings.is_set("FACEBOOK_PAGE_TOKEN"):
        try:
            ensure_token_fresh()
        except Exception as e:
            logger.warning("Startup token health check failed: %s", e)
    threading.Thread(target=_token_refresh_loop, daemon=True).start()

    # Posts approved projects when they're due (schedule is kept in the database)
    from core import scheduler
    scheduler.start()

    chat_id = start_bot()
    if chat_id:
        print("📱 Telegram alerts connected.")

    _engine["observer"] = start_watcher(telegram_chat_id=chat_id)


def _port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, port)) == 0


URL = f"http://{HOST}:{PORT}"


def already_running() -> bool:
    """Another Postcraft is already serving on this computer."""
    return _port_in_use(PORT)


def open_when_ready(server: uvicorn.Server):
    while not server.started:
        time.sleep(0.1)
    webbrowser.open(URL)


def prepare() -> uvicorn.Server:
    """Set everything up and start the engine. Returns the web server, not yet running."""
    # 1. Setup secure logging first — redacts secrets from all logs
    setup_secure_logging(LOG_PATH)

    # 2. Load settings (imports any values still in .env on first run)
    settings.init()

    # 3. Run startup security checks
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not run_startup_checks(env_path, settings.get("WATCH_FOLDER")):
        print("❌ Critical security issues found. Please fix them and restart.")
        sys.exit(1)

    # 4. Initialise database
    init_db()

    # 5. Engine in the background
    if settings.missing_for_setup():
        print("👋 First run: finish the setup wizard in your browser.")
    threading.Thread(target=_start_engine, daemon=True).start()

    from web.app import app
    return uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level="warning", log_config=None))


def shutdown():
    observer = _engine["observer"]
    if observer:
        observer.stop()
        observer.join()
    logger.info("Postcraft stopped")


def main():
    """Run from a terminal: python main.py (the installed app uses postcraft_app.py)."""
    print("=" * 50)
    print("  🎨 POSTCRAFT")
    print("  Finished designs in, ready posts out")
    print("=" * 50)

    if already_running():
        print(f"Postcraft already seems to be running. Opening {URL}")
        webbrowser.open(URL)
        return

    server = prepare()
    print(f"🚀 Postcraft is running at {URL}\n   Press Ctrl+C to stop.\n")
    if os.getenv("POSTCRAFT_NO_BROWSER") != "1":
        threading.Thread(target=open_when_ready, args=(server,), daemon=True).start()
    server.run()
    shutdown()
    print("\n👋 Postcraft stopped.")


if __name__ == "__main__":
    main()
