# One-off test: analyze + content-based grouping
import os
import sys
import json

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(__file__))

from core.logging_setup import setup_logging
from core.analyzer import analyze_design
from core.batch_processor import _flyer_content_json, _format_carousel
from core.project_grouper import apply_grouping, print_project_summary
from core.tracker import get_designs_by_ids, init_db, update_analysis
import sqlite3
from config import DATABASE_PATH

TEST_IDS = [7, 8, 9]


def save_analysis(design_id, file_path, result):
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
        tiktok_carousel_plan=_format_carousel(result.get("tiktok_carousel_plan", [])),
        instagram_hook=result.get("instagram_hook", ""),
        instagram_content_type=result.get("instagram_content_type", ""),
        instagram_carousel_plan=_format_carousel(result.get("instagram_carousel_plan", [])),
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
    text = result.get("flyer_readable_text", "")
    if text:
        print(f"   📄 [{design_id}] Flyer text: {text[:100]}...")


def main():
    setup_logging()
    init_db()

    designs = get_designs_by_ids(TEST_IDS)
    print(f"\n🧪 Testing content-based grouping on {len(designs)} designs...\n")

    for d in designs:
        print(f"🔍 Analyzing: {d['file_name']} (ID {d['id']})...")
        result = analyze_design(d["file_path"])
        if not result:
            print(f"   ⚠️ Analysis failed for {d['file_name']}")
            continue
        save_analysis(d["id"], d["file_path"], result)

    conn = sqlite3.connect(DATABASE_PATH)
    conn.execute("UPDATE designs SET project_id = NULL, sort_order = NULL WHERE id IN (7,8,9)")
    conn.commit()
    conn.close()

    designs = get_designs_by_ids(TEST_IDS)
    print("\n🔍 Comparing flyer content to find related projects...\n")
    result = apply_grouping(designs)
    print_project_summary(result)


if __name__ == "__main__":
    main()
