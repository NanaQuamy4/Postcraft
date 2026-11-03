# ============================================================
#  Flyer content extraction & comparison helpers
# ============================================================

import json
import re


def normalize_text(value):
    if not value:
        return ""
    text = str(value).lower().strip()
    text = re.sub(r"[^\w\s@+#.-]", " ", text)
    return re.sub(r"\s+", " ", text)


def parse_flyer_content(raw):
    """Parse flyer_content JSON from the database."""
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"flyer_readable_text": str(raw)}


def content_fingerprint(design):
    """Build a comparable fingerprint from extracted flyer content."""
    data = parse_flyer_content(design.get("flyer_content"))
    identifiers = data.get("content_identifiers") or {}

    parts = [
        design.get("project_client"),
        design.get("event_name"),
        design.get("event_date"),
        design.get("theme"),
        identifiers.get("organization"),
        identifiers.get("event_or_program"),
        identifiers.get("dates"),
        identifiers.get("location"),
        identifiers.get("phone_or_contact"),
        identifiers.get("website_or_handle"),
        identifiers.get("tagline_or_theme"),
        data.get("flyer_readable_text"),
        data.get("flyer_purpose"),
    ]
    return normalize_text(" ".join(p for p in parts if p))


def shared_content_fields(a, b):
    """Return list of human-readable shared content signals between two designs."""
    data_a = parse_flyer_content(a.get("flyer_content"))
    data_b = parse_flyer_content(b.get("flyer_content"))
    id_a = data_a.get("content_identifiers") or {}
    id_b = data_b.get("content_identifiers") or {}

    shared = []
    field_labels = {
        "organization": "same organization",
        "event_or_program": "same event/program",
        "dates": "same date",
        "location": "same location",
        "phone_or_contact": "same contact",
        "website_or_handle": "same website/handle",
        "tagline_or_theme": "same tagline/theme",
    }

    for key, label in field_labels.items():
        va, vb = normalize_text(id_a.get(key)), normalize_text(id_b.get(key))
        if va and vb and (va == vb or va in vb or vb in va):
            shared.append(label)

    for field, label in [
        ("project_client", "same client"),
        ("event_name", "same event name"),
        ("event_date", "same event date"),
    ]:
        va, vb = normalize_text(a.get(field)), normalize_text(b.get(field))
        if va and vb and (va == vb or va in vb or vb in va):
            shared.append(label)

    return shared


def designs_are_content_related(a, b, min_shared=1):
    """True if two designs share enough flyer content to be one project."""
    shared = shared_content_fields(a, b)
    if len(shared) >= min_shared:
        return True, shared

    fp_a, fp_b = content_fingerprint(a), content_fingerprint(b)
    if not fp_a or not fp_b:
        return False, []

    tokens_a = set(fp_a.split())
    tokens_b = set(fp_b.split())
    overlap = tokens_a & tokens_b
    stop = {
        "the", "and", "for", "with", "flyer", "design", "event", "your",
        "our", "from", "this", "that",
    }
    # The designer's own city and country appear on most of their flyers, so they
    # don't show two flyers belong together
    from core import settings
    stop |= {w.strip(",.").lower() for w in settings.get("BRAND_LOCATION").split()}
    meaningful = {t for t in overlap if len(t) > 3 and t not in stop}
    if len(meaningful) >= 3:
        return True, [f"shared text: {', '.join(sorted(meaningful)[:5])}"]

    return False, []


def build_content_summary(design):
    """Short summary of what was read from the flyer."""
    data = parse_flyer_content(design.get("flyer_content"))
    identifiers = data.get("content_identifiers") or {}
    lines = []
    if data.get("flyer_readable_text"):
        text = data["flyer_readable_text"]
        lines.append(f"Text on flyer: {text[:300]}{'...' if len(text) > 300 else ''}")
    if data.get("flyer_purpose"):
        lines.append(f"Purpose: {data['flyer_purpose']}")
    for key in ("organization", "event_or_program", "dates", "location", "phone_or_contact"):
        if identifiers.get(key):
            lines.append(f"{key.replace('_', ' ').title()}: {identifiers[key]}")
    return lines
