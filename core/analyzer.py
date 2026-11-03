# ============================================================
#  DESIGN AGENT — AI Analyzer with Fallback (Secured)
#  Tries: Gemini → Groq → OpenRouter
# ============================================================

# Security: all AI responses are sanitised before use
from core.security import (
    sanitise_json_output, validate_ai_response,
    validate_file_path, get_limiter, Secrets
)

import base64
import json
import logging
import os
import threading

import google.genai as genai
import requests
from groq import Groq as GroqClient
from PIL import Image

from core import settings
from core.scheduling import local_time_rule
from core.flyer_content import (
    designs_are_content_related,
    parse_flyer_content,
)
from core.copy_rules import COPY_RULES_SKILL, clean_caption_fields
from core.instagram_skill import INSTAGRAM_GROWTH_SKILL
from core.tiktok_skill import TIKTOK_GROWTH_SKILL

logger = logging.getLogger(__name__)

# Clients are rebuilt whenever the key changes in Settings, so a new key
# works straight away without restarting the engine.
_clients = {}
_clients_lock = threading.Lock()


def _cached_client(name, key, factory):
    if not key:
        return None
    with _clients_lock:
        cached = _clients.get(name)
        if cached and cached[0] == key:
            return cached[1]
        client = factory(key)
        _clients[name] = (key, client)
        return client


def get_gemini_client():
    # 60s per request: when Google is overloaded, calls can hang instead of failing
    return _cached_client(
        "gemini", settings.get("GEMINI_API_KEY"),
        lambda k: genai.Client(api_key=k, http_options=genai.types.HttpOptions(timeout=60000)),
    )


def get_groq_client():
    # Extra retries: the SDK waits out free-tier per-minute limits when several designs arrive at once
    return _cached_client("groq", settings.get("GROQ_API_KEY"), lambda k: GroqClient(api_key=k, max_retries=4))


def gemini_generate(contents):
    """Try each model in GEMINI_MODEL (comma-separated) until one answers."""
    client = get_gemini_client()
    if not client:
        raise RuntimeError("No Gemini key configured")
    last_error = None
    for model in settings.get("GEMINI_MODEL"):
        try:
            return client.models.generate_content(model=model, contents=contents)
        except Exception as e:
            logger.warning("Gemini model %s failed: %s", model, str(e)[:100])
            last_error = e
    raise last_error or RuntimeError("No Gemini models configured")


IMAGE_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def load_image(file_path):
    """Load image using Pillow."""
    return Image.open(file_path)


def get_image_mime(file_path):
    """Return MIME type for supported image extensions."""
    ext = os.path.splitext(file_path)[1].lower()
    return IMAGE_MIME_TYPES.get(ext, "image/jpeg")


def image_to_base64(file_path):
    """Convert image to base64 for vision APIs."""
    with open(file_path, "rb") as image_file:
        return base64.standard_b64encode(image_file.read()).decode("utf-8")


def image_data_url(file_path, max_size=None):
    """Build a data URL for vision API requests. Resize if max_size set (for batch grouping)."""
    image = load_image(file_path)
    if max_size:
        image = image.copy()
        image.thumbnail((max_size, max_size))
        import io
        buf = io.BytesIO()
        # Always JPEG when shrinking: a PNG of the same size can be several times
        # bigger and pushes multi-image requests over Groq's size limit
        image.convert("RGB").save(buf, format="JPEG", quality=82)
        encoded = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
        return f"data:image/jpeg;base64,{encoded}"
    mime = get_image_mime(file_path)
    encoded = image_to_base64(file_path)
    return f"data:{mime};base64,{encoded}"


# JSON fields read straight off the flyer
_FACT_FIELDS = """  "analysis": "Brief description of what this flyer/design is about",
  "event_name": "Name of the event or project if visible, else null",
  "event_date": "Date if visible on the flyer, else null",
  "theme": "The mood or theme (e.g. wedding, church event, business launch)",
  "key_people_or_brands": ["Any names, brands or handles visible on the flyer"],
  "project_client": "Client, brand, church, or organization name if visible or inferable, else null",
  "project_type": "One of: brand_work | event_art | program | campaign | social_media | standalone",
  "visual_signature": "Short fingerprint for matching related work: dominant colors, style, recurring text/themes",
  "sequence_hint": "If part of a series: chronological clue (e.g. day 1, poster vs ticket) else null",
  "flyer_readable_text": "ALL main text readable on the flyer — headlines, body, dates, names, contacts. Transcribe as accurately as possible.",
  "flyer_purpose": "What this specific asset is: main poster | ticket | social media variant | day 2 banner | price list | invitation | program schedule | logo sheet | other",
  "content_identifiers": {
    "organization": "Church, brand, business, or client name on flyer or null",
    "event_or_program": "Event, program, campaign, or service name or null",
    "dates": "Any dates visible or null",
    "location": "Venue, city, address or null",
    "phone_or_contact": "Phone, email, WhatsApp or null",
    "website_or_handle": "Website or social handle or null",
    "tagline_or_theme": "Main slogan, theme, or subject or null"
  },
  "design_notes": "Key design choices a designer would point out: hierarchy, colour palette, typography, layout, hero element"
"""

_CAPTION_FIELDS = """  "caption_instagram": "Instagram caption (150-250 chars): hook in first line, searchable keywords (flyer design, graphic designer, niche terms), question or rating prompt, save/share CTA. NO hashtags in caption.",
  "instagram_hook": "First 2-second scroll-stopping hook for Reel or carousel slide 1",
  "instagram_content_type": "One of: portfolio | before_after | design_tips | client_work | mistake_analysis | transformation | reel",
  "instagram_carousel_plan": ["Slide 1 hook", "Slide 2 value", "Slide 3 value", "Slide 4 value", "Slide 5 final design + CTA"],
  "instagram_story_idea": "One Story frame idea — poll, question, BTS, or WIP related to this design",
  "caption_tiktok": "Engagement-driving TikTok caption (under 120 chars): ask a question or invite debate/rating — never bland announcements. Include 1-2 searchable keywords. NO hashtags in caption.",
  "tiktok_hook": "First 1-3 second scroll-stopping hook text for video or carousel slide 1",
  "tiktok_content_type": "One of: portfolio_showcase | transformation | redesign_reveal | design_education | storytelling",
  "tiktok_carousel_plan": ["Slide 1 hook text", "Slide 2 problem", "Slide 3 process", "Slide 4 improvement", "Slide 5 final + CTA"],
  "caption_facebook": "Warm Facebook caption (200-250 chars), conversational, invites comments/shares. NO hashtags in caption.",
  "hashtags_instagram": "#tag1 #tag2 #tag3 #tag4 #tag5",
  "hashtags_tiktok": "#tag1 #tag2 #tag3 #tag4 #tag5",
  "hashtags_facebook": "#tag1 #tag2 #tag3",
  "hashtag_strategy": "One sentence explaining why these tag mixes were chosen for this specific post",
  "suggested_tags": ["@account1", "@account2"],
  "best_posting_time": "Best time to post for the target audience, in UTC plus the brand's home-base local time e.g. 16:00 UTC (4PM local)"
"""


def _prompt_header():
    BRAND_NAME, BRAND_NICHE, BRAND_LOCATION, TARGET_AUDIENCE = (
        settings.get(k) for k in ("BRAND_NAME", "BRAND_NICHE", "BRAND_LOCATION", "TARGET_AUDIENCE"))
    return f"""You are an elite social media strategist for a {BRAND_NICHE} brand called "{BRAND_NAME}" (home base: {BRAND_LOCATION}).
You deeply understand how Instagram, TikTok, and Facebook algorithms rank and distribute content in 2025–2026.

TARGET AUDIENCE: {TARGET_AUDIENCE}
{local_time_rule()}
Write every caption, hook, and hashtag so the post can travel across borders. Do NOT mention the brand's
home country or city, or address one nationality ("Ghanaian designers", "Nigerian brands"), unless the
flyer itself is about that place.
"""


def _strategy_rules():
    BRAND_NAME, BRAND_TONE = settings.get("BRAND_NAME"), settings.get("BRAND_TONE")
    return f"""
PLATFORM HASHTAG RULES — follow each platform's algorithm precisely:

INSTAGRAM (hashtags_instagram — exactly 8-12 tags):
- Hashtags classify content for Explore/Search; they support discovery but are NOT the primary growth driver.
- Use 5–15 relevant tags (target 8–12): mix broad design tags + niche content tags. Global tags only.
- Mix: 2-3 broad (#graphicdesign, #flyerdesign), 6-9 niche (post-specific), and at most 1 location tag — only for physical events/local businesses, taken from the flyer's own venue.
- Tags MUST match visible content — irrelevant tags hurt reach.
- Include searchable niche tags (e.g. #WeddingFlyer, #ChurchFlyer, #BrandDesign).
- Avoid spam tags (#like4like, #followme). Optional branded tag for {BRAND_NAME}.

{INSTAGRAM_GROWTH_SKILL}

TIKTOK (hashtags_tiktok — exactly 5 tags, no more):
- TikTok allows up to 5 hashtags per post — use all 5 slots strategically.
- Hashtags help TikTok CLASSIFY content for FYP; they do not directly cause virality. Relevance is mandatory.
- Mix: 2 niche/industry tags + 3 content-specific tags. No geographic tag unless the flyer promotes a physical event (then use the flyer's venue city).
- Example design mix: #graphicdesign #flyerdesign #graphicdesigner + 2 post-specific.
- Only use trending tags if they genuinely match — mismatched trends HURT distribution.
- Keyword-style searchable tags (e.g. #DNATesting, #WeddingFlyer, #ChurchFlyer).

{TIKTOK_GROWTH_SKILL}

{COPY_RULES_SKILL}

FACEBOOK (hashtags_facebook — exactly 2-4 tags):
- Facebook algorithm prioritizes meaningful engagement (comments, shares, saves) over hashtags.
- Use FEWER, highly relevant tags — 2-4 max. Hashtag spam reduces organic reach on Pages.
- Prefer topic tags that match Facebook Groups and interest communities (#SmallBusiness, #EventPlanning, #BrandDesign).
- For event/service flyers: include 1 industry tag + 1 location tag from the flyer's venue + 1 optional branded tag.
- Tags should support the caption's conversation goal, not replace it.

GENERAL RULES:
- Every hashtag must be directly tied to what is VISIBLE in the design (text, imagery, industry, event type).
- suggested_tags: real account TYPES to tag (clients, venues, vendors visible or implied on the flyer).
- Captions must sound human and {BRAND_TONE}, never robotic or generic.
- If text on the flyer is unclear, infer intelligently from visuals, colors, and layout.
- For flyer_readable_text and content_identifiers: READ the flyer carefully — grouping depends on accurate text extraction.
- Return ONLY the JSON object — no markdown, no explanation outside the JSON.
"""


def get_prompt():
    """Full single-call prompt: read the flyer and write all captions (Gemini, OpenRouter)."""
    return f"""{_prompt_header()}
Analyze this design/flyer image carefully and respond ONLY with a valid JSON object in this exact format, no extra text:

{{
{_FACT_FIELDS.rstrip()},
{_CAPTION_FIELDS.rstrip()}
}}
{_strategy_rules()}"""


def get_extraction_prompt():
    """Short vision prompt: only read the flyer. Keeps image requests inside Groq's free-tier token limit."""
    return f"""
Read this design/flyer image carefully and respond ONLY with a valid JSON object in this exact format, no extra text:

{{
{_FACT_FIELDS.rstrip()}
}}

- Transcribe flyer_readable_text exactly as printed. Grouping related designs depends on accurate text.
- If text is unclear, infer from visuals, colours and layout, and say so in analysis.
- Return ONLY the JSON object.
"""


def get_caption_prompt(facts):
    """Text-only prompt: write captions from facts already read off the flyer."""
    return f"""{_prompt_header()}
These facts were read from the design/flyer image:
{json.dumps(facts, indent=2, ensure_ascii=False)}

Using ONLY these facts, respond ONLY with a valid JSON object in this exact format, no extra text:

{{
{_CAPTION_FIELDS.rstrip()}
}}
{_strategy_rules()}"""


def parse_json_response(raw_text):
    """Extract and parse JSON from response."""
    try:
        raw_text = raw_text.strip()
        # Reasoning models (e.g. Qwen) may prefix a <think>...</think> block
        if "</think>" in raw_text:
            raw_text = raw_text.split("</think>", 1)[1].strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.split("```")[1]
            if raw_text.startswith("json"):
                raw_text = raw_text[4:]
        raw_text = raw_text.strip()
        # Tolerate stray text around the JSON object
        start, end = raw_text.find("{"), raw_text.rfind("}")
        if start != -1 and end > start:
            raw_text = raw_text[start:end + 1]
        return json.loads(raw_text)
    except (json.JSONDecodeError, AttributeError):
        return None


def build_vision_message(file_path):
    """Build a multimodal message with prompt and image."""
    return [
        {"type": "text", "text": get_prompt()},
        {
            "type": "image_url",
            "image_url": {"url": image_data_url(file_path)},
        },
    ]


def try_gemini(file_path):
    """Try analyzing with Google Gemini."""
    if not get_gemini_client():
        logger.warning("Gemini skipped: no API key configured")
        return None

    logger.info("Trying Gemini (Fallback 1)...")
    try:
        image = load_image(file_path)
        response = gemini_generate([get_prompt(), image])
        result = parse_json_response(response.text)
        if result:
            logger.info("Gemini succeeded")
            return result
    except Exception as e:
        logger.warning("Gemini failed: %s", str(e)[:100])
    return None


def try_groq(file_path):
    """Try analyzing with Groq vision model."""
    groq_client = get_groq_client()
    if not groq_client:
        logger.warning("Groq skipped: no API key configured")
        return None

    # Groq's free tier allows ~8K tokens/minute per model, too small for image + full
    # strategy prompt. So: vision model reads the flyer, text model writes the captions.
    logger.info("Trying Groq (Primary)...")
    try:
        response = groq_client.chat.completions.create(
            model=settings.get("GROQ_VISION_MODEL"),
            messages=[{"role": "user", "content": [
                {"type": "text", "text": get_extraction_prompt()},
                {"type": "image_url", "image_url": {"url": image_data_url(file_path, max_size=1024)}},
            ]}],
            max_tokens=4096,
        )
        facts = parse_json_response(response.choices[0].message.content)
        if not facts:
            logger.warning("Groq vision returned no usable JSON")
            return None

        response = groq_client.chat.completions.create(
            model=settings.get("GROQ_TEXT_MODEL"),
            messages=[{"role": "user", "content": get_caption_prompt(facts)}],
            max_tokens=2500,
            reasoning_effort="low",  # free-tier TPM counts reserved output tokens too
        )
        captions = parse_json_response(response.choices[0].message.content)
        if captions:
            logger.info("Groq succeeded")
            return {**facts, **captions}
        logger.warning("Groq caption step returned no usable JSON")
    except Exception as e:
        logger.warning("Groq failed: %s", str(e)[:200])
    return None


def try_openrouter(file_path):
    """Try analyzing with OpenRouter vision model."""
    OPENROUTER_API_KEY = settings.get("OPENROUTER_API_KEY")
    if not OPENROUTER_API_KEY:
        logger.warning("OpenRouter skipped: no API key configured")
        return None

    logger.info("Trying OpenRouter (Fallback 2, optional)...")
    try:
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "HTTP-Referer": "designagent",
            },
            json={
                "model": settings.get("OPENROUTER_MODEL"),
                "messages": [
                    {"role": "user", "content": build_vision_message(file_path)}
                ],
                "max_tokens": 2048,
            },
            timeout=60,
        )

        if response.status_code == 200:
            result = parse_json_response(
                response.json()["choices"][0]["message"]["content"]
            )
            if result:
                logger.info("OpenRouter succeeded")
                return result
        else:
            logger.warning("OpenRouter HTTP %s", response.status_code)
    except Exception as e:
        logger.warning("OpenRouter failed: %s", str(e)[:100])
    return None


def analyze_design(file_path):
    """
    Intelligent fallback analyzer.
    Tries: Groq → Gemini → OpenRouter
    (Groq is primary — fastest and most reliable on free tier)
    """
    logger.info("Analyzing design: %s", os.path.basename(file_path))

    # Groq first — proven working, fast, generous free tier
    result = try_groq(file_path)
    if result:
        return clean_caption_fields(result)

    # Gemini as fallback
    result = try_gemini(file_path)
    if result:
        return clean_caption_fields(result)

    # OpenRouter as last resort
    result = try_openrouter(file_path)
    if result:
        return clean_caption_fields(result)

    logger.error("All AI services failed for %s", os.path.basename(file_path))
    return None


def _build_grouping_prompt(designs_meta):
    """Prompt for grouping — must READ flyer content, not filenames or drop timing."""
    meta_json = json.dumps(designs_meta, indent=2)
    BRAND_NAME, BRAND_LOCATION = settings.get("BRAND_NAME"), settings.get("BRAND_LOCATION")
    return f"""
You are a creative director reviewing design files for {BRAND_NAME} ({BRAND_LOCATION}).

CRITICAL: Group designs ONLY if the FLYER CONTENT proves they belong to the same project.
You MUST read every attached image carefully — transcribe and compare the text, names, dates, contacts, and program details visible ON each flyer.

Do NOT group based on:
- Similar colors or design style alone
- Being dropped at the same time
- Same designer watermark ({BRAND_NAME})
- Vague category (both are "church flyers" but different churches = NOT related)

DO group when flyer content shows the SAME:
- Organization / client / church / brand name
- Event or program name (e.g. "Youth Week 2026", "DNA Testing Services")
- Campaign or service (e.g. same product launch, same wedding couple)
- Date + venue + event combination
- Phone number / contact belonging to same client

Pre-extracted content hints (verify against the images — images are the source of truth):
{meta_json}

For each image attached after a label "DESIGN ID X", read ALL visible text on that flyer.

Decide posting order from content:
- "chronological_story" — day 1→2→3, announcement→details→ticket, before→after
- "mood_board" — same campaign, order: hero poster → variants → detail slides
- "portfolio_set" — client showcase, strongest first

Respond ONLY with valid JSON:
{{
  "content_review": [
    {{"design_id": 1, "what_this_flyer_is": "1 sentence from reading the flyer", "key_text_found": ["headline", "date", "client name"]}}
  ],
  "projects": [
    {{
      "project_name": "From flyer content e.g. St Mary's Youth Week 2026",
      "project_type": "brand_work | event_art | program | campaign | mixed",
      "display_mode": "mood_board | chronological_story | portfolio_set",
      "display_mode_reason": "Why this order fits the content",
      "content_match_evidence": "Exact shared content: same event name X, same phone Y, same church Z",
      "grouping_confidence": "high | medium | low",
      "design_ids_ordered": [1, 3, 2],
      "asset_types": ["logo_primary", "mockup_packaging", "social_square"],
      "order_labels": ["Slide 1: main announcement poster", "Slide 2: day 2 schedule", "Slide 3: ticket variant"],
      "post_caption_hint": "Unified caption if posting as one carousel"
    }}
  ],
  "standalone_design_ids": [4],
  "standalone_reasons": {{"4": "Different client/event — content shows unrelated DNA clinic vs church program"}}
}}

Rules:
- content_review must include EVERY design id
- Only group with clear content evidence — when unsure, keep separate (standalone)
- Never merge unrelated clients or events
- Every design id appears exactly once
- order_labels length must match design_ids_ordered length
"""


def _labeled_images_content(designs):
    """Build multimodal content with design ID labels before each image."""
    content = [{"type": "text", "text": _build_grouping_prompt(_designs_meta_for_grouping(designs))}]
    for d in designs:
        path = d.get("file_path")
        if not path or not os.path.exists(path):
            continue
        content.append({
            "type": "text",
            "text": f"\n--- DESIGN ID {d['id']}: {d.get('file_name', 'flyer')} — READ ALL TEXT ON THIS FLYER ---",
        })
        content.append({
            "type": "image_url",
            "image_url": {"url": image_data_url(path, max_size=512)},
        })
    return content


def _designs_meta_for_grouping(designs):
    """Build metadata summary including extracted flyer content for grouping."""
    meta = []
    for d in designs:
        data = parse_flyer_content(d.get("flyer_content"))
        identifiers = data.get("content_identifiers") or {}
        meta.append({
            "id": d["id"],
            "file_name": d.get("file_name"),
            "flyer_readable_text": data.get("flyer_readable_text") or (d.get("ai_analysis") or "")[:300],
            "flyer_purpose": data.get("flyer_purpose"),
            "content_identifiers": identifiers,
            "project_client": d.get("project_client"),
            "event_name": d.get("event_name"),
            "event_date": d.get("event_date") if d.get("event_date") else None,
            "sequence_hint": d.get("sequence_hint"),
        })
    return meta


def _try_group_groq(designs):
    """Group by reading flyer content from all images."""
    groq_client = get_groq_client()
    if not groq_client:
        return None
    try:
        response = groq_client.chat.completions.create(
            model=settings.get("GROQ_VISION_MODEL"),
            messages=[{"role": "user", "content": _labeled_images_content(designs)}],
            max_tokens=4096,
        )
        return parse_json_response(response.choices[0].message.content)
    except Exception as e:
        logger.warning("Groq grouping failed: %s", str(e)[:100])
        return None


def _try_group_gemini(designs):
    """Group by reading flyer content from all images."""
    if not get_gemini_client():
        return None
    try:
        contents = [_build_grouping_prompt(_designs_meta_for_grouping(designs))]
        for d in designs:
            path = d.get("file_path")
            if not path or not os.path.exists(path):
                continue
            contents.append(f"\n--- DESIGN ID {d['id']}: {d.get('file_name')} — READ ALL TEXT ---")
            img = load_image(path)
            img.thumbnail((1024, 1024))
            contents.append(img)
        response = gemini_generate(contents)
        return parse_json_response(response.text)
    except Exception as e:
        logger.warning("Gemini grouping failed: %s", str(e)[:100])
        return None


def _heuristic_group(designs):
    """Fallback: group only when extracted flyer content clearly matches."""
    assigned = set()
    projects = []
    standalone = []

    for i, seed in enumerate(designs):
        if seed["id"] in assigned:
            continue
        cluster = [seed]
        evidence_parts = []

        for j, other in enumerate(designs):
            if i == j or other["id"] in assigned:
                continue
            related, shared = designs_are_content_related(seed, other)
            if related:
                cluster.append(other)
                evidence_parts.extend(shared)

        if len(cluster) == 1:
            standalone.append(seed["id"])
            assigned.add(seed["id"])
            continue

        cluster.sort(key=lambda x: (x.get("sequence_hint") or "", x.get("detected_at", "")))
        unique_evidence = list(dict.fromkeys(evidence_parts))
        projects.append({
            "project_name": (
                cluster[0].get("project_client")
                or cluster[0].get("event_name")
                or parse_flyer_content(cluster[0].get("flyer_content"))
                .get("content_identifiers", {})
                .get("event_or_program")
                or cluster[0].get("file_name", "Project")
            ),
            "project_type": cluster[0].get("project_type") or "campaign",
            "display_mode": "chronological_story" if any(c.get("sequence_hint") for c in cluster) else "mood_board",
            "display_mode_reason": "Ordered by content sequence hints" if any(c.get("sequence_hint") for c in cluster) else "Grouped by matching flyer content",
            "content_match_evidence": ", ".join(unique_evidence) or "Matching organization/event/contact on flyers",
            "grouping_confidence": "medium" if unique_evidence else "low",
            "design_ids_ordered": [c["id"] for c in cluster],
            "order_labels": [
                f"Slide {n}: {parse_flyer_content(c.get('flyer_content')).get('flyer_purpose') or c.get('file_name')}"
                for n, c in enumerate(cluster, 1)
            ],
            "post_caption_hint": cluster[0].get("caption_instagram", ""),
        })
        assigned.update(c["id"] for c in cluster)

    for d in designs:
        if d["id"] not in assigned:
            standalone.append(d["id"])

    return {"projects": projects, "standalone_design_ids": standalone}


def group_designs(designs):
    """
    Group analyzed designs into related projects with story/mood-board order.
    designs: list of design dicts from the database (must include id, file_path, metadata).
    """
    if not designs:
        return {"projects": [], "standalone_design_ids": []}
    if len(designs) == 1:
        d = designs[0]
        return {
            "projects": [{
                "project_name": d.get("project_client") or d.get("event_name") or d.get("file_name", "Design"),
                "project_type": d.get("project_type") or "standalone",
                "display_mode": "portfolio_set",
                "display_mode_reason": "Single design drop",
                "grouping_confidence": "high",
                "design_ids_ordered": [d["id"]],
                "order_labels": ["Main design"],
                "post_caption_hint": d.get("caption_instagram", ""),
            }],
            "standalone_design_ids": [],
        }

    designs_meta = _designs_meta_for_grouping(designs)

    logger.info("Grouping %s designs by flyer content...", len(designs))
    result = _try_group_groq(designs)
    if not result:
        result = _try_group_gemini(designs)
    if not result:
        logger.warning("AI content grouping failed, using content-matching fallback")
        result = _heuristic_group(designs)

    if result.get("content_review"):
        for review in result["content_review"]:
            logger.info(
                "Flyer ID %s: %s",
                review.get("design_id"),
                review.get("what_this_flyer_is", "")[:80],
            )

    return result
