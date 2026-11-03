# ============================================================
#  POSTCRAFT — Batch Processor
#  Waits for related files to finish dropping, then groups them
# ============================================================

import logging
import os
import threading
import time
import json

from core import settings
from core.analyzer import analyze_design
from core.output import print_design_result
from core.project_grouper import apply_grouping, print_project_summary
from core.tracker import (
    add_design,
    get_designs_by_ids,
    get_unanalyzed_design_id,
    get_ungrouped_recent,
    is_already_tracked,
    update_analysis,
)

logger = logging.getLogger(__name__)

# Only one batch may run at a time (timer thread vs overlapping flushes).
_BATCH_LOCK = threading.Lock()


def _format_carousel(carousel):
    if isinstance(carousel, list):
        return "\n".join(f"  {i + 1}. {slide}" for i, slide in enumerate(carousel))
    return str(carousel) if carousel else ""


def _flyer_content_json(result):
    """Store extracted flyer text for content-based grouping."""
    return json.dumps({
        "flyer_readable_text": result.get("flyer_readable_text", ""),
        "flyer_purpose": result.get("flyer_purpose", ""),
        "content_identifiers": result.get("content_identifiers", {}),
    }, ensure_ascii=False)


def _process_single_design(file_path):
    """Analyze one design and save results. Returns design_id or None."""
    time.sleep(2)

    # Bucket uploads are added on upload, and failed analyses can be retried:
    # both are tracked but not analyzed yet, so carry on with them
    design_id = get_unanalyzed_design_id(file_path)
    if design_id is None:
        if is_already_tracked(file_path):
            logger.info("Already tracked, skipping: %s", os.path.basename(file_path))
            return None
        design_id = add_design(file_path)
        if design_id is None:
            return None

    result = analyze_design(file_path)
    if not result:
        logger.warning("Analysis failed: %s", os.path.basename(file_path))
        return design_id

    tiktok_carousel = result.get("tiktok_carousel_plan", [])
    ig_carousel = result.get("instagram_carousel_plan", [])

    update_analysis(
        design_id=design_id,
        analysis=result.get("analysis", ""),
        caption_ig=result.get("caption_instagram", ""),
        caption_tt=result.get("caption_tiktok", ""),
        caption_fb=result.get("caption_facebook", ""),
        hashtags_ig=result.get("hashtags_instagram", result.get("hashtags", "")),
        hashtags_tt=result.get("hashtags_tiktok", ""),
        hashtags_fb=result.get("hashtags_facebook", ""),
        hashtag_strategy=result.get("hashtag_strategy", ""),
        tags=", ".join(result.get("suggested_tags", [])),
        tiktok_hook=result.get("tiktok_hook", ""),
        tiktok_content_type=result.get("tiktok_content_type", ""),
        tiktok_carousel_plan=_format_carousel(tiktok_carousel),
        instagram_hook=result.get("instagram_hook", ""),
        instagram_content_type=result.get("instagram_content_type", ""),
        instagram_carousel_plan=_format_carousel(ig_carousel),
        instagram_story_idea=result.get("instagram_story_idea", ""),
        project_client=result.get("project_client") or "",
        project_type=result.get("project_type") or "standalone",
        visual_signature=result.get("visual_signature") or "",
        event_name=result.get("event_name") or "",
        theme=result.get("theme") or "",
        sequence_hint=result.get("sequence_hint") or "",
        event_date=result.get("event_date") or "",
        flyer_content=_flyer_content_json(result),
        flyer_purpose=result.get("flyer_purpose") or "",
    )

    if result.get("flyer_readable_text"):
        preview = result["flyer_readable_text"][:120]
        print(f"   📄 Flyer text read: {preview}{'...' if len(result['flyer_readable_text']) > 120 else ''}")

    print_design_result(file_path, result)
    return design_id


def process_batch(file_paths, telegram_chat_id=None):
    """Analyze a batch of files, then group related work into projects."""
    with _BATCH_LOCK:
        _process_batch_locked(file_paths, telegram_chat_id=telegram_chat_id)


def _process_batch_locked(file_paths, telegram_chat_id=None):
    batch_ids = []
    for path in file_paths:
        logger.info("Processing batch file: %s", os.path.basename(path))
        design_id = _process_single_design(path)
        if design_id:
            batch_ids.append(design_id)

    if not batch_ids:
        return

    lookback_designs = get_ungrouped_recent(settings.get("PROJECT_GROUPING_LOOKBACK_MINUTES"))
    all_ids = list(dict.fromkeys(
        [d["id"] for d in lookback_designs] + batch_ids
    ))

    designs = get_designs_by_ids(all_ids)
    # Designs the AI couldn't read stay in the Bucket (Couldn't read → Retry)
    # instead of becoming projects with no captions
    ungrouped = [d for d in designs if d.get("project_id") is None and d.get("ai_analysis")]

    if not ungrouped:
        return

    print("\n🔍 Comparing flyer content to find related projects...")
    logger.info("Grouping %s design(s) by flyer content...", len(ungrouped))
    grouping_result = apply_grouping(ungrouped)
    print_project_summary(grouping_result)

    # Send Telegram notifications for all ready projects
    try:
        from core.project_grouper import notify_telegram
        notify_telegram(grouping_result, telegram_chat_id)
    except Exception as e:
        logger.warning("Telegram notify failed: %s", e)


class BatchProcessor:
    """Debounces folder drops so multi-file projects are grouped together."""

    def __init__(self, window_seconds=None, telegram_chat_id=None):
        self._window = window_seconds or settings.get("PROJECT_BATCH_WINDOW_SECONDS")
        self._lock = threading.Lock()
        self._pending = []
        self._timer = None
        self._telegram_chat_id = telegram_chat_id

    def enqueue(self, file_path):
        """Add a file to the pending batch and reset the wait timer."""
        with self._lock:
            if file_path not in self._pending:
                self._pending.append(file_path)
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(self._window, self._flush)
            self._timer.daemon = True
            self._timer.start()
            count = len(self._pending)
        logger.info(
            "Queued %s (%s file(s) waiting, %ss window)",
            os.path.basename(file_path), count, self._window,
        )
        if count > 1:
            print(f"📥 {count} files detected — waiting {self._window}s to group related work...")

    def _flush(self):
        with self._lock:
            paths = self._pending[:]
            self._pending.clear()
            self._timer = None

        if paths:
            print(f"\n🔄 Processing batch of {len(paths)} file(s)...")
            process_batch(paths, telegram_chat_id=self._telegram_chat_id)
