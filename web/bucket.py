# ============================================================
#  POSTCRAFT — Bucket
#  Designs uploaded in the browser instead of dropped in a
#  folder. Files are checked, saved under data/bucket, added to
#  the tracker straight away (so they show up), then handed to
#  the engine after a short wait so related uploads are grouped.
# ============================================================

import hashlib
import io
import logging
import os
import re
import shutil
import threading
import time
import uuid

from PIL import Image

from config import BUCKET_DIR, DATA_DIR
from core import settings
from core.security import MAX_FILE_SIZE_BYTES, allowed_image_dirs, validate_file_path
from core.tracker import add_design, delete_design, find_design_by_hash, get_design, list_designs_with_projects

logger = logging.getLogger(__name__)

THUMB_DIR = os.path.join(DATA_DIR, "thumbs")
MAX_FILES_PER_UPLOAD = 30
_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def _safe_name(original: str, ext: str) -> str:
    """Keep a readable version of the uploaded name, without anything a path could abuse."""
    stem = os.path.splitext(os.path.basename(original or ""))[0]
    stem = re.sub(r"[^\w\- ().]+", "", stem).strip(" .")[:80] or "design"
    return stem + ext


# ------------------------------------------------------------
#  Queue: waits for more uploads, then runs the engine
# ------------------------------------------------------------

class BucketQueue:
    def __init__(self):
        self._lock = threading.Lock()
        self._waiting: list[str] = []
        self._running: set[str] = set()
        self._timer: threading.Timer | None = None
        self.flush_at = 0.0

    def add(self, paths: list[str]):
        window = settings.get("PROJECT_BATCH_WINDOW_SECONDS")
        with self._lock:
            self._waiting.extend(p for p in paths if p not in self._waiting)
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(window, self._flush)
            self._timer.daemon = True
            self._timer.start()
            self.flush_at = time.time() + window

    def state_of(self, path: str) -> str | None:
        with self._lock:
            if path in self._waiting:
                return "waiting"
            if path in self._running:
                return "analyzing"
        return None

    @property
    def busy(self) -> bool:
        with self._lock:
            return bool(self._waiting or self._running)

    def _flush(self):
        with self._lock:
            paths, self._waiting = self._waiting, []
            self._running.update(paths)
            self._timer = None
        try:
            from core.batch_processor import process_batch
            from core.telegram_bot import get_chat_id
            chat_id = get_chat_id() if settings.is_set("TELEGRAM_BOT_TOKEN") else None
            logger.info("Bucket: processing %d upload(s)", len(paths))
            process_batch(paths, telegram_chat_id=chat_id)
        except Exception:
            logger.exception("Bucket batch failed")
        finally:
            with self._lock:
                self._running.difference_update(paths)


queue = BucketQueue()


# ------------------------------------------------------------
#  Uploads
# ------------------------------------------------------------

def save_upload(filename: str, data: bytes) -> dict:
    """Check and store one uploaded file. Returns a result for the interface."""
    name = os.path.basename(filename or "design")
    if len(data) > MAX_FILE_SIZE_BYTES:
        return {"name": name, "result": "rejected", "reason": "Bigger than 50 MB"}
    if not data:
        return {"name": name, "result": "rejected", "reason": "The file is empty"}

    # Trust the file's contents, not its name
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()
    except Exception:
        return {"name": name, "result": "rejected", "reason": "Not an image Postcraft can read (use JPG, PNG or WEBP)"}
    if fmt not in _FORMATS:
        return {"name": name, "result": "rejected", "reason": f"{fmt} images aren't supported (use JPG, PNG or WEBP)"}

    existing = find_design_by_hash(hashlib.md5(data).hexdigest())
    if existing:
        return {"name": name, "result": "duplicate", "reason": f"Already in Postcraft as {existing['file_name']}",
                "id": existing["id"]}

    folder = os.path.join(BUCKET_DIR, uuid.uuid4().hex[:12])
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, _safe_name(name, _FORMATS[fmt]))
    with open(path, "wb") as f:
        f.write(data)

    design_id = add_design(path)
    if design_id is None:  # lost a race with an identical upload
        shutil.rmtree(folder, ignore_errors=True)
        return {"name": name, "result": "duplicate", "reason": "Already in Postcraft"}
    return {"name": name, "result": "added", "id": design_id, "path": path}


# ------------------------------------------------------------
#  Listing
# ------------------------------------------------------------

def _state(row: dict) -> str:
    queued = queue.state_of(row["file_path"])
    if queued:
        return queued
    if not row["analyzed"]:
        return "failed"
    if row["status"] == "posted" or row["project_status"] == "posted":
        return "posted"
    if row["project_status"] == "approved":
        return "scheduled"
    if row["project_status"] == "rejected":
        return "rejected"
    if row["project_id"] is None and queue.busy:
        return "analyzing"  # analyzed, grouping still to come
    return "ready"


def list_items(limit: int = 200) -> dict:
    items = []
    bucket_root = os.path.abspath(BUCKET_DIR)
    for row in list_designs_with_projects(limit):
        items.append({
            "id": row["id"],
            "name": row["file_name"],
            "state": _state(row),
            "project": row["project_name"],
            "project_id": row["project_id"],
            "added": row["detected_at"],
            "source": "bucket" if os.path.abspath(row["file_path"]).startswith(bucket_root) else "folder",
        })
    return {
        "items": items,
        "busy": queue.busy,
        "waiting_seconds": max(0, round(queue.flush_at - time.time())) if queue.busy else 0,
    }


def design_file(design_id: int) -> str | None:
    """Path of a design's image, only if it lives in an allowed folder."""
    design = get_design(design_id)
    if not design:
        return None
    ok, _ = validate_file_path(design["file_path"], allowed_image_dirs())
    return design["file_path"] if ok else None


def thumbnail(design_id: int) -> str | None:
    """A small JPEG preview, made once and cached."""
    thumb = os.path.join(THUMB_DIR, f"{design_id}.jpg")
    if os.path.exists(thumb):
        return thumb
    source = design_file(design_id)
    if not source:
        return None
    os.makedirs(THUMB_DIR, exist_ok=True)
    with Image.open(source) as img:
        img = img.convert("RGB")
        img.thumbnail((640, 640))
        img.save(thumb, "JPEG", quality=82)
    return thumb


# ------------------------------------------------------------
#  Fixing failed uploads
# ------------------------------------------------------------

def retry(design_id: int) -> bool:
    path = design_file(design_id)
    row = next((r for r in list_designs_with_projects(1000) if r["id"] == design_id), None)
    if not path or not row or row["analyzed"] or queue.state_of(path):
        return False
    queue.add([path])
    return True


def remove(design_id: int) -> bool:
    """Remove a design that hasn't been analyzed. Only Bucket files are deleted from disk;
    files in the watch folder are the user's own and are left alone."""
    row = next((r for r in list_designs_with_projects(1000) if r["id"] == design_id), None)
    if not row or row["analyzed"] or queue.state_of(row["file_path"]):
        return False
    delete_design(design_id)
    path = os.path.abspath(row["file_path"])
    if path.startswith(os.path.abspath(BUCKET_DIR) + os.sep):
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
    thumb = os.path.join(THUMB_DIR, f"{design_id}.jpg")
    if os.path.exists(thumb):
        os.remove(thumb)
    return True
