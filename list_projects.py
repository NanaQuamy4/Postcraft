# ============================================================
#  DESIGN AGENT — List Projects
#  View grouped projects ready for scheduling
#  Usage: python list_projects.py
# ============================================================

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(__file__))

from core.tracker import get_all_projects, init_db


def main():
    init_db()
    projects = get_all_projects()

    if not projects:
        print("No projects yet. Drop designs into your watch folder.")
        return

    print("\n" + "=" * 50)
    print("  📦 YOUR PROJECT GROUPS (for scheduling)")
    print("=" * 50)

    for item in projects:
        project = item["project"]
        designs = item["designs"]
        mode = (project.get("display_mode") or "mood_board").replace("_", " ").title()

        print(f"\n🗂️  [{project['id']}] {project['name']}")
        print(f"   Type: {project.get('project_type')} | Order: {mode} | Status: {project.get('status')}")
        if project.get("display_mode_reason"):
            print(f"   Why: {project['display_mode_reason']}")
        if project.get("content_match_evidence"):
            print(f"   ✅ Same project: {project['content_match_evidence']}")
        print(f"   Images ({len(designs)}) — post together in this order:")
        for d in designs:
            label = f" — {d.get('order_label')}" if d.get("order_label") else ""
            print(f"      {d.get('sort_order', '?')}. {d.get('file_name')}{label}")
        if project.get("post_caption_hint"):
            hint = project["post_caption_hint"]
            print(f"   💬 Caption hint: {hint[:100]}{'...' if len(hint) > 100 else ''}")

    print("\n" + "=" * 50)
    print("Tip: Related images in the same project = one carousel/post.")
    print("Standalone projects = post separately.\n")


if __name__ == "__main__":
    main()
