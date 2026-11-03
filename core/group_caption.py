# ============================================================
#  DESIGN AGENT — Group Caption Generator
#  Writes ONE unified caption for a grouped project carousel
#  instead of separate captions per design
# ============================================================

import json
import logging
import os

logger = logging.getLogger(__name__)


def build_group_caption_prompt(project_name, project_type, designs, ordered_asset_types):
    """
    Build the AI prompt for generating a single unified caption
    for a carousel of related designs.
    """
    from core.social_media_principles import SOCIAL_MEDIA_PRINCIPLES_SKILL
    from core.tiktok_skill import TIKTOK_GROWTH_SKILL
    from core.instagram_skill import INSTAGRAM_GROWTH_SKILL
    from core.copy_rules import COPY_RULES_SKILL
    from config import BRAND_NAME, BRAND_NICHE, BRAND_LOCATION, BRAND_TONE, BRAND_INSTAGRAM, TARGET_AUDIENCE
    from core.scheduling import local_time_rule

    # Summarize what each slide contains
    slides_summary = "\n".join([
        f"  Slide {i+1} ({ordered_asset_types[i] if i < len(ordered_asset_types) else 'design'}): "
        f"{str(d.get('ai_analysis') or d.get('file_name') or 'Design')[:120]}"
        for i, d in enumerate(designs)
    ])

    # Gather all flyer text across the project
    all_flyer_text = " | ".join(filter(None, [
        str(d.get("flyer_readable_text") or d.get("ai_analysis") or "")
        for d in designs
    ]))

    # One image is a single post: there is nothing to swipe. Saying "swipe" on it
    # reads as a mistake and costs trust, so the format rules depend on the count.
    single = len(designs) == 1
    if single:
        post_format = (
            "You are writing captions for a SINGLE-IMAGE POST: one design, posted on its own.\n"
            "There is only ONE image. NEVER mention swiping, slides, a carousel, \"the full set\" or "
            "\"the full layout\". Talk about this one design."
        )
        format_task = "Write one caption for each platform about this single design."
        ig_shape = "Hook → the design's story → save or share CTA"
        tt_shape = "Bold hook + engagement question"
        intro_text = "Short overlay text for the image (under 8 words — the hook the viewer sees first)"
    else:
        post_format = (
            "You are writing captions for a CAROUSEL POST — multiple related designs posted together as one post.\n"
            f"This is NOT separate posts. This is ONE carousel with {len(designs)} slides."
        )
        format_task = (
            "Write ONE unified caption for each platform that treats ALL slides as a single cohesive post.\n"
            "The caption should introduce the WHOLE PROJECT — not describe individual slides.\n"
            "Reference the carousel format naturally (\"swipe to see all →\", \"slide through →\")."
        )
        ig_shape = "Hook → project story → swipe CTA → save CTA"
        tt_shape = "Bold hook + swipe prompt + engagement question"
        intro_text = "Short overlay text for Slide 1 of the carousel (under 8 words — the hook the viewer sees first)"

    prompt = f"""
You are a social media expert for {BRAND_NAME}, a {BRAND_NICHE} (home base: {BRAND_LOCATION}).

TARGET AUDIENCE: {TARGET_AUDIENCE}
{local_time_rule()}
Write captions, hooks, and hashtags that can travel across borders. Do NOT mention the brand's home
country or city, or address one nationality, unless the project itself is about that place.

{post_format}

PROJECT NAME: {project_name}
PROJECT TYPE: {project_type}
TOTAL SLIDES: {len(designs)}

CONTENT (what each image shows):
{slides_summary}

TEXT VISIBLE ACROSS ALL FLYERS:
{all_flyer_text[:500]}

{SOCIAL_MEDIA_PRINCIPLES_SKILL}

{INSTAGRAM_GROWTH_SKILL}

{TIKTOK_GROWTH_SKILL}

{COPY_RULES_SKILL}

━━━ YOUR TASK ━━━
{format_task}

Respond ONLY with valid JSON, no markdown, no explanation:

{{
  "project_caption_instagram": "Full Instagram caption (150-300 chars). {ig_shape}. No hashtags here.",
  "project_hook_instagram": "First line only — the scroll-stopper (under 15 words)",
  "project_caption_tiktok": "TikTok caption (under 120 chars). {tt_shape}.",
  "project_hook_tiktok": "TikTok hook (under 10 words)",
  "project_caption_facebook": "Facebook caption (200-300 chars). Warm storytelling tone. Introduce the project, invite reaction.",
  "project_hashtags_instagram": "#tag1 #tag2 #tag3 #tag4 #tag5 #tag6 #tag7 #tag8",
  "project_hashtags_tiktok": "#tag1 #tag2 #tag3 #tag4 #tag5",
  "project_hashtags_facebook": "#tag1 #tag2 #tag3",
  "project_suggested_tags": ["@account1", "@account2"],
  "project_story_idea": "One Instagram Story idea tied to this post (poll, BTS, teaser, rating)",
  "project_best_post_time": "Best time to post this specific project for the target audience, in UTC plus home-base local time (e.g. Tuesday 16:00 UTC)",
  "project_carousel_intro_text": "{intro_text}",
  "project_repurpose_plan": ["3-4 follow-up post ideas to repurpose this project over the next 2 weeks"]
}}
"""
    return prompt


def generate_group_caption(project_name, project_type, designs, ordered_asset_types,
                            gemini_key=None, groq_key=None, openrouter_key=None):
    """
    Generate a single unified group caption for a project carousel.
    Tries the fallback chain: Gemini → Groq → OpenRouter
    Returns a dict with all caption fields.
    """
    prompt = build_group_caption_prompt(
        str(project_name or "Untitled"), str(project_type or "campaign"), designs, ordered_asset_types
    )

    from core.copy_rules import clean_caption_fields

    result, error = _try_groq_text(prompt, groq_key)
    if result:
        logger.info("Group caption generated via Groq for: %s", project_name)
        return clean_caption_fields(result)

    result, error = _try_gemini_text(prompt, gemini_key)
    if result:
        logger.info("Group caption generated via Gemini for: %s", project_name)
        return clean_caption_fields(result)

    result, error = _try_openrouter_text(prompt, openrouter_key)
    if result:
        logger.info("Group caption generated via OpenRouter for: %s", project_name)
        return clean_caption_fields(result)

    logger.warning("All providers failed for group caption: %s. %s", project_name, error)
    return None


def _clean_json(raw):
    raw = (raw or "").strip()
    if "</think>" in raw:
        raw = raw.split("</think>", 1)[1].strip()
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1] if len(parts) > 1 else raw
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        raw = raw[start:end + 1]
    return raw


def _try_groq_text(prompt, api_key):
    if not api_key:
        return None, "No Groq key"
    try:
        from groq import Groq
        from config import GROQ_TEXT_MODEL
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=GROQ_TEXT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2500,
            reasoning_effort="low",  # free-tier TPM counts reserved output tokens too
        )
        raw = response.choices[0].message.content
        return json.loads(_clean_json(raw)), None
    except Exception as e:
        return None, f"Groq text failed: {e}"


def _try_gemini_text(prompt, api_key):
    if not api_key:
        return None, "No Gemini key"
    try:
        from core.analyzer import get_gemini_client, gemini_generate
        if not get_gemini_client():
            return None, "No Gemini key"
        response = gemini_generate(prompt)
        return json.loads(_clean_json(response.text)), None
    except Exception as e:
        return None, f"Gemini text failed: {e}"


def _try_openrouter_text(prompt, api_key):
    if not api_key:
        return None, "No OpenRouter key"
    try:
        import requests
        from config import OPENROUTER_MODEL
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": OPENROUTER_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 4096,
            },
            timeout=60,
        )
        raw = response.json()["choices"][0]["message"]["content"]
        return json.loads(_clean_json(raw)), None
    except Exception as e:
        return None, f"OpenRouter text failed: {e}"


def print_group_caption(project_name, caption_data):
    """Print the unified group caption to terminal."""
    if not caption_data:
        return

    print("\n" + "=" * 55)
    print(f"  🎯 UNIFIED GROUP CAPTION — {project_name}")
    print("=" * 55)

    print(f"\n📌 CAROUSEL SLIDE 1 OVERLAY TEXT:")
    print(f"   \"{caption_data.get('project_carousel_intro_text', '')}\"")

    print(f"\n📱 INSTAGRAM CAROUSEL:")
    print(f"   🪝 Hook: {caption_data.get('project_hook_instagram', '')}")
    print(f"   Caption: {caption_data.get('project_caption_instagram', '')}")
    print(f"   #️⃣  {caption_data.get('project_hashtags_instagram', '')}")

    print(f"\n🎵 TIKTOK CAROUSEL:")
    print(f"   🪝 Hook: {caption_data.get('project_hook_tiktok', '')}")
    print(f"   Caption: {caption_data.get('project_caption_tiktok', '')}")
    print(f"   #️⃣  {caption_data.get('project_hashtags_tiktok', '')}")

    print(f"\n📘 FACEBOOK:")
    print(f"   {caption_data.get('project_caption_facebook', '')}")
    print(f"   #️⃣  {caption_data.get('project_hashtags_facebook', '')}")

    tags = caption_data.get('project_suggested_tags', [])
    if tags:
        print(f"\n🏷️  TAG: {', '.join(tags)}")

    print(f"\n📖 STORY IDEA: {caption_data.get('project_story_idea', '')}")
    print(f"⏰ Best time: {caption_data.get('project_best_post_time', '7PM')}")

    repurpose = caption_data.get('project_repurpose_plan', [])
    if repurpose:
        print(f"\n♻️  REPURPOSE PLAN (follow-up posts):")
        for i, idea in enumerate(repurpose, 1):
            print(f"   {i}. {idea}")

    print("=" * 55 + "\n")
