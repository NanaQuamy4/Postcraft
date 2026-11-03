# ============================================================
#  DESIGN AGENT — Project Grouper (with Group Captions)
#  Groups related designs, orders them smartly,
#  and generates ONE unified caption per project carousel
# ============================================================

import logging
import os

from core.analyzer import group_designs
from core.design_ordering import smart_order_designs, explain_ordering
from core.group_caption import generate_group_caption, print_group_caption
from core.tracker import assign_designs_to_project, create_project, get_design, update_project_caption

logger = logging.getLogger(__name__)


def apply_grouping(designs):
    """
    1. AI groups related designs into projects
    2. Smart ordering arranges each project's assets correctly
    3. Group caption generates ONE unified caption per carousel
    """
    grouping = group_designs(designs)

    # Load API keys for caption generation
    from core import settings
    gemini_key  = settings.get("GEMINI_API_KEY")
    groq_key    = settings.get("GROQ_API_KEY")
    openrouter_key = settings.get("OPENROUTER_API_KEY")

    output = {
        "projects": [],
        "standalone": [],
        "standalone_reasons": grouping.get("standalone_reasons", {}),
    }

    for project_data in grouping.get("projects", []):
        design_ids = project_data.get("design_ids_ordered", [])
        if not design_ids:
            continue

        project_designs = [get_design(did) for did in design_ids if get_design(did)]
        project_type    = project_data.get("project_type", "campaign")
        project_name    = project_data.get("project_name", "Untitled Project")

        # ── STEP 1: Smart ordering ──
        ordered_result = smart_order_designs(project_designs, project_type=project_type)
        explain_ordering(ordered_result, project_name)

        ordered_designs     = [item["design"] for item in ordered_result]
        ordered_asset_types = [item["asset_type"] for item in ordered_result]
        order_labels        = [item["order_label"] for item in ordered_result]

        # ── STEP 2: ONE unified group caption for the whole carousel ──
        logger.info("Generating unified group caption for: %s", project_name)
        print(f"\n✍️  Writing unified caption for '{project_name}' carousel...")

        group_caption = generate_group_caption(
            project_name       = project_name,
            project_type       = project_type,
            designs            = ordered_designs,
            ordered_asset_types= ordered_asset_types,
            gemini_key         = gemini_key,
            groq_key           = groq_key,
            openrouter_key     = openrouter_key,
        )
        print_group_caption(project_name, group_caption)

        # ── STEP 3: Save to database ──
        project_id = create_project(
            name                = project_name,
            project_type        = project_type,
            display_mode        = project_data.get("display_mode", "mood_board"),
            display_mode_reason = project_data.get("display_mode_reason", ""),
            post_caption_hint   = project_data.get("post_caption_hint", ""),
            grouping_confidence = project_data.get("grouping_confidence", "medium"),
            content_match_evidence = project_data.get("content_match_evidence", ""),
        )

        # Save group captions to project record
        if group_caption and project_id:
            update_project_caption(project_id, group_caption)

        # Save ordered designs
        ordered_for_db = [
            {
                "design_id":   item["design"]["id"],
                "order_label": item["order_label"],
            }
            for item in ordered_result
        ]
        assign_designs_to_project(project_id, ordered_for_db)

        output["projects"].append({
            "project_id":        project_id,
            **project_data,
            "design_ids_ordered":  [item["design"]["id"] for item in ordered_result],
            "order_labels":        order_labels,
            "asset_types":         ordered_asset_types,
            "designs":             ordered_designs,
            "group_caption":       group_caption,
        })

    # ── Standalone designs ──
    for design_id in grouping.get("standalone_design_ids", []):
        design = get_design(design_id)
        if not design:
            continue

        ordered_result = smart_order_designs([design], project_type=design.get("project_type"))
        asset_type     = ordered_result[0]["asset_type"] if ordered_result else "main_poster"

        # Standalone still gets a single-image group caption
        group_caption = generate_group_caption(
            project_name        = str(design.get("file_name") or f"Design {design_id}"),
            project_type        = str(design.get("project_type") or "standalone"),
            designs             = [design],
            ordered_asset_types = [asset_type],
            gemini_key          = gemini_key,
            groq_key            = groq_key,
            openrouter_key      = openrouter_key,
        )

        project_id = create_project(
            name                = design.get("file_name", f"Design {design_id}"),
            project_type        = design.get("project_type") or "standalone",
            display_mode        = "portfolio_set",
            display_mode_reason = "Standalone — post separately",
            post_caption_hint   = design.get("caption_instagram", ""),
            grouping_confidence = "high",
        )
        if group_caption and project_id:
            update_project_caption(project_id, group_caption)

        assign_designs_to_project(project_id, [{
            "design_id":   design_id,
            "order_label": ordered_result[0]["order_label"] if ordered_result else "Single post",
        }])

        print_group_caption(design.get("file_name"), group_caption)

        output["standalone"].append({
            "project_id":  project_id,
            "design_id":   design_id,
            "design":      design,
            "asset_type":  asset_type,
            "group_caption": group_caption,
        })

    return output


def print_project_summary(grouping_result):
    """Print a clean summary of all grouped projects."""
    projects   = grouping_result.get("projects", [])
    standalone = grouping_result.get("standalone", [])

    if not projects and not standalone:
        return

    print("\n" + "=" * 55)
    print("  📦 PROJECT GROUPING — ready for scheduling")
    print("=" * 55)

    for proj in projects:
        mode       = proj.get("display_mode", "mood_board").replace("_", " ").title()
        confidence = proj.get("grouping_confidence", "?")
        asset_types= proj.get("asset_types", [])

        print(f"\n🗂️  PROJECT: {proj.get('project_name')} (ID: {proj['project_id']})")
        print(f"   Type: {proj.get('project_type')} | Mode: {mode} | Confidence: {confidence}")

        if proj.get("content_match_evidence"):
            print(f"   ✅ Grouped because: {proj['content_match_evidence']}")

        print(f"   📋 CAROUSEL ORDER:")
        designs     = proj.get("designs", [])
        order_labels= proj.get("order_labels", [])

        for i, design in enumerate(designs):
            label  = order_labels[i] if i < len(order_labels) else f"Slide {i+1}"
            asset  = asset_types[i].replace("_", " ").title() if i < len(asset_types) else ""
            fname  = design.get("file_name", f"Design {i+1}")
            print(f"      {i+1}. {fname}  [{asset}]  → {label}")

        gc = proj.get("group_caption") or {}
        if gc.get("project_caption_instagram"):
            hint = gc["project_caption_instagram"]
            print(f"\n   💬 Instagram caption: {hint[:120]}{'...' if len(hint)>120 else ''}")
        if gc.get("project_best_post_time"):
            print(f"   ⏰ Best time: {gc['project_best_post_time']}")

    for item in standalone:
        design  = item.get("design", {})
        asset   = item.get("asset_type", "").replace("_", " ").title()
        reasons = grouping_result.get("standalone_reasons") or {}
        reason  = reasons.get(str(item.get("design_id"))) or reasons.get(item.get("design_id"))
        print(f"\n📄 STANDALONE: {design.get('file_name')} (ID: {item['project_id']})")
        print(f"   🏷️  Asset type: {asset}")
        if reason:
            print(f"   ❌ Kept separate: {reason}")

    print("\n" + "=" * 55 + "\n")


def notify_telegram(grouping_result, chat_id):
    """Send Telegram notifications for all ready projects."""
    if not chat_id:
        return
    try:
        from core.telegram_bot import notify_project_ready
        for proj in grouping_result.get("projects", []):
            notify_project_ready(
                project_id     = proj["project_id"],
                project_name   = proj.get("project_name", "Untitled"),
                project_type   = proj.get("project_type", "campaign"),
                ordered_designs= proj.get("designs", []),
                order_labels   = proj.get("order_labels", []),
                asset_types    = proj.get("asset_types", []),
                group_caption  = proj.get("group_caption"),
                chat_id        = chat_id,
            )
        for item in grouping_result.get("standalone", []):
            notify_project_ready(
                project_id     = item["project_id"],
                project_name   = item["design"].get("file_name", "Standalone"),
                project_type   = item.get("asset_type", "standalone"),
                ordered_designs= [item["design"]],
                order_labels   = ["Single post"],
                asset_types    = [item.get("asset_type", "main_poster")],
                group_caption  = item.get("group_caption"),
                chat_id        = chat_id,
            )
    except Exception as e:
        logger.warning("Telegram notify error: %s", e)
