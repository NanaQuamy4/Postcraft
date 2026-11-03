# ============================================================
#  DESIGN AGENT — Folder Watcher
#  Monitors your design folder for new files
# ============================================================

import logging
import os

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from config import SUPPORTED_EXTENSIONS, PROJECT_BATCH_WINDOW_SECONDS, WATCH_FOLDER
from core.batch_processor import BatchProcessor
from core.tracker import is_already_tracked

logger = logging.getLogger(__name__)


class DesignHandler(FileSystemEventHandler):
    """Handles new file events in the watched folder."""

    def __init__(self, telegram_chat_id=None):
        self.processor = BatchProcessor(telegram_chat_id=telegram_chat_id)

    def _queue_file(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in SUPPORTED_EXTENSIONS:
            return
        if not os.path.isfile(file_path):
            return
        logger.info("New design detected: %s", os.path.basename(file_path))
        self.processor.enqueue(file_path)

    def on_created(self, event):
        if event.is_directory:
            return
        self._queue_file(event.src_path)

    def on_moved(self, event):
        """Windows drag-and-drop often fires moved, not created."""
        if event.is_directory:
            return
        self._queue_file(event.dest_path)


def scan_folder_for_new_designs(processor):
    """Pick up files already in the folder when the agent starts."""
    found = 0
    for name in os.listdir(WATCH_FOLDER):
        path = os.path.join(WATCH_FOLDER, name)
        ext = os.path.splitext(name)[1].lower()
        if ext not in SUPPORTED_EXTENSIONS or not os.path.isfile(path):
            continue
        if is_already_tracked(path):
            continue
        logger.info("Found untracked file on startup: %s", name)
        processor.enqueue(path)
        found += 1
    if found:
        print(f"📂 Found {found} untracked file(s) in folder — processing...")


def start_watcher(telegram_chat_id=None):
    """Start watching the design folder."""
    if not os.path.exists(WATCH_FOLDER):
        print(f"❌ Folder not found: {WATCH_FOLDER}")
        print("Please update WATCH_FOLDER in your .env file")
        return

    print(f"\n🚀 Design Agent is running!")
    print(f"👀 Watching folder: {WATCH_FOLDER}")
    print(f"📂 Supported types: {', '.join(SUPPORTED_EXTENSIONS)}")
    print(f"📦 Batch window: {PROJECT_BATCH_WINDOW_SECONDS}s (groups related drops)")
    print("Drop designs into the folder — multi-file projects will be grouped automatically.")
    print("Press Ctrl+C to stop.\n")

    logger.info("Watching folder: %s", WATCH_FOLDER)

    event_handler = DesignHandler(telegram_chat_id=telegram_chat_id)
    scan_folder_for_new_designs(event_handler.processor)
    observer = Observer()
    observer.schedule(event_handler, WATCH_FOLDER, recursive=False)
    observer.start()

    try:
        while True:
            import time
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        logger.info("Design Agent stopped")
        print("\n👋 Design Agent stopped.")

    observer.join()
