# ============================================================
#  DESIGN AGENT — Smart Design Ordering System
#  Understands design hierarchy and arranges assets correctly
#  for carousel posting based on what each asset communicates
# ============================================================

import logging
import re

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
#  DESIGN ASSET TAXONOMY
#  Defines every possible asset type and its carousel position
# ─────────────────────────────────────────────────────────────

ASSET_HIERARCHY = {
    # ── BRAND IDENTITY PROJECTS (logo, branding, corporate) ──
    "brand_identity": {
        "order": [
            "logo_primary",          # 1. Primary logo — the hero, always first
            "logo_variations",       # 2. Logo on light/dark, horizontal/stacked
            "brand_colors",          # 3. Color palette
            "typography",            # 4. Fonts and type system
            "mockup_stationery",     # 5. Business card, letterhead
            "mockup_apparel",        # 6. T-shirt, uniform, cap
            "mockup_signage",        # 7. Signage, storefront, billboard
            "mockup_packaging",      # 8. Bag, box, tag, label
            "mockup_digital",        # 9. Website, app, phone screen
            "social_media_template", # 10. Instagram post/story templates
            "brand_guide",           # 11. Full brand guide sheet
        ],
        "reasoning": "Logo introduces the brand. Variations show versatility. Mockups prove real-world application. Social templates show digital presence.",
    },

    # ── EVENT / CHURCH / PROGRAM PROJECTS ──
    "event_art": {
        "order": [
            "main_poster",           # 1. Hero poster — biggest, most info
            "social_square",         # 2. Instagram square version
            "social_story",          # 3. Instagram/WhatsApp story (9:16)
            "pullup_banner",         # 4. Pull-up/roll-up banner (tall)
            "flyer_a5",              # 5. A5 handbill/flyer
            "ticket",                # 6. Entry ticket
            "program_schedule",      # 7. Program booklet/order of service
            "invitation",            # 8. Personal invitation card
            "backdrop",              # 9. Stage backdrop / photo backdrop
            "digital_ad",            # 10. Online ad variant
        ],
        "reasoning": "Main poster establishes the event. Social formats show shareability. Physical formats show print-ready delivery.",
    },

    # ── FASHION / COUTURE / CLOTHING BRAND ──
    "fashion_brand": {
        "order": [
            "logo_primary",          # 1. Logo — brand identity first
            "lookbook_hero",         # 2. Hero fashion shot / model shot
            "product_detail",        # 3. Clothing close-up / fabric detail
            "collection_grid",       # 4. Full collection flat lay
            "mockup_hangtag",        # 5. Price tag / hang tag
            "mockup_bag",            # 6. Shopping bag
            "mockup_packaging",      # 7. Box, tissue, packaging
            "mockup_label",          # 8. Clothing label / care tag
            "social_media_post",     # 9. Instagram promotional post
            "price_list",            # 10. Services / pricing flyer
            "contact_card",          # 11. Business card / WhatsApp card
        ],
        "reasoning": "Logo first establishes brand. Fashion visuals tell the story. Mockups prove commercial quality. Pricing closes the sale.",
    },

    # ── CHURCH / MINISTRY BRAND ──
    "ministry_brand": {
        "order": [
            "logo_primary",          # 1. Church/ministry logo
            "main_poster",           # 2. Main service/event poster
            "program_schedule",      # 3. Order of service / program
            "social_square",         # 4. Social media post
            "social_story",          # 5. WhatsApp/Instagram story
            "pullup_banner",         # 6. Pull-up banner
            "invitation",            # 7. Personal invite card
            "backdrop",              # 8. Stage/altar backdrop
        ],
        "reasoning": "Logo anchors ministry identity. Main poster introduces the event. Program shows structure. Social formats maximize reach.",
    },

    # ── BUSINESS / COMMERCIAL CAMPAIGN ──
    "campaign": {
        "order": [
            "hero_poster",           # 1. Campaign hero image
            "product_showcase",      # 2. Product / service highlight
            "offer_flyer",           # 3. Promotion / discount flyer
            "social_square",         # 4. Instagram post
            "social_story",          # 5. Story format
            "price_list",            # 6. Pricing / menu
            "contact_card",          # 7. Contact / business card
        ],
        "reasoning": "Hero grabs attention. Product builds desire. Offer drives action. Social extends reach.",
    },

    # ── GENERAL / MIXED ──
    "standalone": {
        "order": ["main_poster", "variant", "detail", "social_media_post"],
        "reasoning": "Best design leads. Variants and details follow.",
    },
}


# ─────────────────────────────────────────────────────────────
#  ASSET TYPE CLASSIFIER
#  Reads flyer_purpose + analysis text to identify asset type
# ─────────────────────────────────────────────────────────────

ASSET_KEYWORDS = {
    "logo_primary": [
        "logo", "primary logo", "main logo", "brand mark", "wordmark",
        "logomark", "logotype", "icon", "emblem", "symbol",
    ],
    "logo_variations": [
        "logo variation", "logo version", "logo on dark", "logo on light",
        "horizontal logo", "stacked logo", "logo sheet", "logo system",
        "alternate logo", "logo white", "logo black",
    ],
    "brand_colors": [
        "color palette", "colour palette", "brand colors", "brand colours",
        "color guide", "color system", "swatches",
    ],
    "typography": [
        "typography", "font", "typeface", "type system", "font pairing",
        "heading font", "body font",
    ],
    "mockup_stationery": [
        "business card", "letterhead", "envelope", "stationery",
        "compliments slip", "notepad",
    ],
    "mockup_apparel": [
        "t-shirt", "tshirt", "shirt", "uniform", "jersey", "cap",
        "hat", "hoodie", "apron", "apparel", "wearable",
    ],
    "mockup_signage": [
        "signage", "sign", "billboard", "storefront", "shop front",
        "banner mockup", "outdoor", "hoarding",
    ],
    "mockup_packaging": [
        "shopping bag", "paper bag", "box", "packaging", "wrapper",
        "pouch", "sachet", "bottle", "cup", "mug",
    ],
    "mockup_bag": [
        "shopping bag", "bag mockup", "paper bag", "carrier bag",
    ],
    "mockup_hangtag": [
        "hang tag", "hangtag", "price tag", "swing tag", "label tag",
    ],
    "mockup_label": [
        "clothing label", "care label", "woven label", "neck label",
        "garment label",
    ],
    "mockup_digital": [
        "website mockup", "app mockup", "phone mockup", "screen mockup",
        "digital mockup", "ui mockup", "laptop mockup",
    ],
    "social_media_template": [
        "social media template", "instagram template", "post template",
        "story template", "feed template", "social template",
    ],
    "social_square": [
        "instagram post", "facebook post", "social post", "square post",
        "1:1", "social square", "social media post", "ig post",
    ],
    "social_story": [
        "instagram story", "whatsapp story", "story format", "9:16",
        "vertical story", "story slide", "stories",
    ],
    "main_poster": [
        "main poster", "hero poster", "event poster", "announcement poster",
        "poster", "main flyer", "hero flyer", "announcement",
    ],
    "pullup_banner": [
        "pull up", "pullup", "roll up", "rollup", "x-banner",
        "retractable banner", "standing banner", "banner stand",
    ],
    "flyer_a5": [
        "flyer", "handbill", "a5", "handout", "leaflet", "mini flyer",
    ],
    "ticket": [
        "ticket", "entry ticket", "admission", "pass", "event ticket",
    ],
    "program_schedule": [
        "program", "programme", "order of service", "schedule",
        "timetable", "itinerary", "agenda", "booklet",
    ],
    "invitation": [
        "invitation", "invite", "rsvp", "personal invite",
        "invitation card", "wedding invitation",
    ],
    "backdrop": [
        "backdrop", "background", "stage backdrop", "photo backdrop",
        "step and repeat", "altar backdrop", "banner backdrop",
    ],
    "brand_guide": [
        "brand guide", "brand book", "style guide", "brand manual",
        "brand standards", "guidelines",
    ],
    "lookbook_hero": [
        "lookbook", "fashion shot", "model", "editorial",
        "campaign photo", "fashion photo",
    ],
    "product_detail": [
        "detail shot", "close up", "texture", "fabric", "stitching",
        "product photo", "zoom",
    ],
    "collection_grid": [
        "collection", "flat lay", "grid", "lineup", "range",
        "full collection",
    ],
    "hero_poster": [
        "hero", "campaign hero", "main visual", "key visual",
    ],
    "product_showcase": [
        "product showcase", "product highlight", "services", "offerings",
    ],
    "offer_flyer": [
        "offer", "discount", "promo", "promotion", "sale",
        "deal", "special offer",
    ],
    "price_list": [
        "price list", "pricing", "rates", "tariff", "menu",
        "services and prices",
    ],
    "contact_card": [
        "contact", "whatsapp card", "business card", "contact info",
        "reach us", "get in touch",
    ],
    "digital_ad": [
        "digital ad", "online ad", "web banner", "google ad",
        "facebook ad", "sponsored",
    ],
}


def classify_asset(design):
    """
    Identify what type of asset this design is by reading
    flyer_purpose, ai_analysis, and file_name.
    Returns the asset type string.
    """
    from core.flyer_content import parse_flyer_content

    # Build searchable text from all available metadata
    data = parse_flyer_content(design.get("flyer_content"))
    search_text = " ".join(filter(None, [
        design.get("flyer_purpose", ""),
        design.get("ai_analysis", ""),
        design.get("theme", ""),
        design.get("file_name", ""),
        data.get("flyer_readable_text", ""),
        data.get("flyer_purpose", ""),
    ])).lower()

    # Score each asset type by keyword matches
    scores = {}
    for asset_type, keywords in ASSET_KEYWORDS.items():
        score = sum(
            (2 if len(kw.split()) > 1 else 1)  # multi-word matches score higher
            for kw in keywords
            if kw in search_text
        )
        if score > 0:
            scores[asset_type] = score

    if scores:
        best = max(scores, key=scores.get)
        logger.debug(
            "Classified '%s' as '%s' (score: %s)",
            design.get("file_name"), best, scores[best]
        )
        return best

    # Fallback: infer from file name patterns
    fname = design.get("file_name", "").lower()
    if any(x in fname for x in ["logo", "brand", "mark"]):
        return "logo_primary"
    if any(x in fname for x in ["mockup", "mock"]):
        return "mockup_packaging"
    if any(x in fname for x in ["story", "stories"]):
        return "social_story"
    if any(x in fname for x in ["post", "square", "social"]):
        return "social_square"
    if any(x in fname for x in ["banner", "pullup", "rollup"]):
        return "pullup_banner"
    if any(x in fname for x in ["ticket"]):
        return "ticket"
    if any(x in fname for x in ["program", "schedule"]):
        return "program_schedule"
    if any(x in fname for x in ["poster", "flyer"]):
        return "main_poster"

    return "main_poster"  # safe default


# ─────────────────────────────────────────────────────────────
#  SMART ORDERING ENGINE
# ─────────────────────────────────────────────────────────────

def get_project_taxonomy(project_type, designs):
    """
    Determine which taxonomy to use based on project type and design content.
    """
    pt = (project_type or "").lower()

    if any(x in pt for x in ["brand", "logo", "identity", "corporate"]):
        # Check if it's fashion-specific
        texts = " ".join(d.get("ai_analysis", "") + d.get("theme", "") for d in designs).lower()
        if any(x in texts for x in ["fashion", "couture", "clothing", "tailor", "apparel", "wear"]):
            return "fashion_brand"
        return "brand_identity"

    if any(x in pt for x in ["event", "church", "harvest", "program", "ministry", "service"]):
        texts = " ".join(d.get("ai_analysis", "") + d.get("theme", "") for d in designs).lower()
        if any(x in texts for x in ["church", "ministry", "faith", "prayer", "worship", "harvest", "revival"]):
            return "ministry_brand"
        return "event_art"

    if any(x in pt for x in ["fashion", "couture", "clothing", "tailor"]):
        return "fashion_brand"

    if any(x in pt for x in ["campaign", "promo", "launch", "business"]):
        return "campaign"

    # Auto-detect from design content
    all_text = " ".join(
        (d.get("ai_analysis", "") + " " + d.get("theme", "") + " " + d.get("file_name", ""))
        for d in designs
    ).lower()

    if any(x in all_text for x in ["church", "ministry", "harvest", "revival", "faith"]):
        return "ministry_brand"
    if any(x in all_text for x in ["fashion", "couture", "tailor", "clothing"]):
        return "fashion_brand"
    if any(x in all_text for x in ["event", "concert", "conference", "seminar"]):
        return "event_art"
    if any(x in all_text for x in ["logo", "brand", "identity"]):
        return "brand_identity"

    return "campaign"


def smart_order_designs(designs, project_type=None):
    """
    Main ordering function.
    Takes a list of design dicts, returns them sorted in the correct
    carousel posting order with labels explaining each position.

    Returns: list of dicts with keys:
        - design: the original design dict
        - asset_type: classified asset type string
        - position: integer sort position
        - order_label: human-readable label for this slide
        - reason: why this position was chosen
    """
    if not designs:
        return []

    if len(designs) == 1:
        return [{
            "design": designs[0],
            "asset_type": classify_asset(designs[0]),
            "position": 1,
            "order_label": "Slide 1: Main design",
            "reason": "Only design in project",
        }]

    # Classify every design
    classified = []
    for design in designs:
        asset_type = classify_asset(design)
        classified.append({
            "design": design,
            "asset_type": asset_type,
        })
        logger.info(
            "  → %s classified as: %s",
            design.get("file_name"), asset_type
        )

    # Get the right taxonomy for this project
    taxonomy_key = get_project_taxonomy(project_type, designs)
    taxonomy = ASSET_HIERARCHY.get(taxonomy_key, ASSET_HIERARCHY["campaign"])
    ordering = taxonomy["order"]
    reasoning = taxonomy["reasoning"]

    logger.info(
        "Using '%s' ordering taxonomy for project. Reason: %s",
        taxonomy_key, reasoning
    )

    # Score each design based on its position in the taxonomy
    def sort_key(item):
        asset_type = item["asset_type"]
        try:
            return ordering.index(asset_type)
        except ValueError:
            # Unknown type goes to end
            return len(ordering) + 1

    classified.sort(key=sort_key)

    # Build final ordered output with labels
    ASSET_LABELS = {
        "logo_primary":          "Primary Logo",
        "logo_variations":       "Logo Variations",
        "brand_colors":          "Brand Color Palette",
        "typography":            "Typography System",
        "mockup_stationery":     "Stationery Mockup",
        "mockup_apparel":        "Apparel Mockup",
        "mockup_signage":        "Signage Mockup",
        "mockup_packaging":      "Packaging Mockup",
        "mockup_bag":            "Shopping Bag Mockup",
        "mockup_hangtag":        "Hang Tag Mockup",
        "mockup_label":          "Clothing Label",
        "mockup_digital":        "Digital Mockup",
        "social_media_template": "Social Media Templates",
        "social_square":         "Instagram Post",
        "social_story":          "Story Format",
        "main_poster":           "Main Event Poster",
        "pullup_banner":         "Pull-Up Banner",
        "flyer_a5":              "A5 Flyer / Handbill",
        "ticket":                "Event Ticket",
        "program_schedule":      "Program / Order of Service",
        "invitation":            "Invitation Card",
        "backdrop":              "Stage Backdrop",
        "brand_guide":           "Brand Style Guide",
        "lookbook_hero":         "Lookbook / Fashion Shot",
        "product_detail":        "Product Detail Shot",
        "collection_grid":       "Collection Grid",
        "hero_poster":           "Campaign Hero",
        "product_showcase":      "Product / Services",
        "offer_flyer":           "Promotional Offer",
        "price_list":            "Price List",
        "contact_card":          "Contact Card",
        "digital_ad":            "Digital Ad",
    }

    result = []
    for i, item in enumerate(classified, 1):
        asset_type = item["asset_type"]
        label = ASSET_LABELS.get(asset_type, asset_type.replace("_", " ").title())
        result.append({
            "design": item["design"],
            "asset_type": asset_type,
            "position": i,
            "order_label": f"Slide {i}: {label}",
            "reason": f"'{label}' belongs at position {i} in a {taxonomy_key.replace('_', ' ')} carousel. {reasoning}",
        })

    return result


def explain_ordering(ordered_designs, project_name):
    """
    Print a clear explanation of why designs are ordered this way.
    """
    if not ordered_designs:
        return

    print(f"\n🎯 SMART ORDERING — {project_name}")
    print("   The AI arranged these designs in the optimal carousel order:")
    print()

    for item in ordered_designs:
        fname = item["design"].get("file_name", "unknown")
        label = item["order_label"]
        asset = item["asset_type"].replace("_", " ").title()
        print(f"   {item['position']}. {fname}")
        print(f"      → Identified as: {asset}")
        print(f"      → Position: {label}")
    print()

