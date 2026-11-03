# ============================================================
#  DESIGN AGENT — Terminal Output
# ============================================================


def _format_carousel(carousel):
    if isinstance(carousel, list):
        return carousel
    return [carousel] if carousel else []


def print_design_result(file_path, result):
    """Print full analysis for a single design."""
    import os

    tiktok_carousel = _format_carousel(result.get("tiktok_carousel_plan", []))
    ig_carousel = _format_carousel(result.get("instagram_carousel_plan", []))

    print("\n" + "=" * 50)
    print(f"📸 DESIGN: {os.path.basename(file_path)}")
    print(f"📝 About: {result.get('analysis')}")
    if result.get("project_client"):
        print(f"🏢 Client/Project: {result.get('project_client')} ({result.get('project_type', '')})")

    print(f"\n📱 INSTAGRAM ({result.get('instagram_content_type', 'content')}):")
    if result.get("instagram_hook"):
        print(f"   🪝 Hook: {result.get('instagram_hook')}")
    print(f"   Caption: {result.get('caption_instagram')}")
    print(f"   #️⃣  {result.get('hashtags_instagram', result.get('hashtags', ''))}")
    if ig_carousel:
        print("   📑 Carousel plan:")
        for i, slide in enumerate(ig_carousel, 1):
            print(f"      {i}. {slide}")
    if result.get("instagram_story_idea"):
        print(f"   📖 Story: {result.get('instagram_story_idea')}")

    print(f"\n🎵 TIKTOK ({result.get('tiktok_content_type', 'content')}):")
    if result.get("tiktok_hook"):
        print(f"   🪝 Hook: {result.get('tiktok_hook')}")
    print(f"   Caption: {result.get('caption_tiktok')}")
    print(f"   #️⃣  {result.get('hashtags_tiktok', '')}")
    if tiktok_carousel:
        print("   📑 Carousel plan:")
        for i, slide in enumerate(tiktok_carousel, 1):
            print(f"      {i}. {slide}")

    print(f"\n📘 FACEBOOK:\n{result.get('caption_facebook')}")
    print(f"   #️⃣  {result.get('hashtags_facebook', '')}")
    if result.get("hashtag_strategy"):
        print(f"\n💡 Strategy: {result.get('hashtag_strategy')}")
    print(f"\n🏷️  TAG:\n{', '.join(result.get('suggested_tags', []))}")
    print(f"\n⏰ Best time to post: {result.get('best_posting_time')}")
    print("=" * 50 + "\n")
