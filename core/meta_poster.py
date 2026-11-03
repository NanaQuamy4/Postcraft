# ============================================================
#  POSTCRAFT — Meta Poster (Facebook + Instagram)
#  Secured: no hardcoded secrets, input sanitisation,
#  rate limiting, response validation, safe file handling
# ============================================================

import os
import requests
import logging
import time
import base64
from datetime import datetime

from core.security import (
    Secrets, sanitise_caption, sanitise_hashtags,
    validate_file_path, validate_meta_response,
    get_limiter, rate_limited, MAX_FILE_SIZE_BYTES
)

logger = logging.getLogger(__name__)

META_API = "https://graph.facebook.com/v25.0"
REQUESTS_TIMEOUT = 30


# ─────────────────────────────────────────────────────────────
#  CREDENTIALS — from the app settings, never hardcoded
# ─────────────────────────────────────────────────────────────

def get_creds() -> dict:
    return {
        "app_id":     Secrets.get("META_APP_ID"),
        "app_secret": Secrets.get("META_APP_SECRET"),
        "page_id":    Secrets.get("FACEBOOK_PAGE_ID"),
        "page_token": Secrets.get("FACEBOOK_PAGE_TOKEN"),
        "ig_id":      Secrets.get("INSTAGRAM_BUSINESS_ID"),
    }


# ─────────────────────────────────────────────────────────────
#  TOKEN MANAGEMENT
# ─────────────────────────────────────────────────────────────

def _exchange_long_lived(short_token: str) -> str | None:
    """Swap a short-lived token for a long-lived one. Returns None on failure."""
    creds = get_creds()
    if not creds["app_id"] or not creds["app_secret"]:
        return None
    try:
        r = requests.get(
            f"{META_API}/oauth/access_token",
            params={
                "grant_type":        "fb_exchange_token",
                "client_id":         creds["app_id"],
                "client_secret":     creds["app_secret"],
                "fb_exchange_token": short_token,
            },
            timeout=REQUESTS_TIMEOUT
        )
        r.raise_for_status()
        return r.json().get("access_token")
    except Exception as e:
        logger.warning("Token exchange error: %s", e)
        return None


def refresh_long_lived_token(short_token: str) -> str:
    """Convert a short-lived token to a 60-day long-lived token."""
    creds = get_creds()
    try:
        r = requests.get(
            f"{META_API}/oauth/access_token",
            params={
                "grant_type":        "fb_exchange_token",
                "client_id":         creds["app_id"],
                "client_secret":     creds["app_secret"],
                "fb_exchange_token": short_token,
            },
            timeout=REQUESTS_TIMEOUT
        )
        r.raise_for_status()
        data = r.json()
        if "access_token" in data:
            new_token = data["access_token"]
            _save_env_value("FACEBOOK_PAGE_TOKEN", new_token)
            Secrets.clear_cache()
            logger.info("Token refreshed — expires in ~60 days")
            return new_token
        logger.warning("Token refresh failed (no access_token in response)")
        return short_token
    except Exception as e:
        logger.warning("Token refresh error: %s", e)
        return short_token


def check_token_health(page_token: str, app_id: str, app_secret: str) -> dict:
    """Check a token's validity and expiry via Meta's debug_token endpoint."""
    try:
        r = requests.get(
            f"{META_API}/debug_token",
            params={
                "input_token":  page_token,
                "access_token": f"{app_id}|{app_secret}",
            },
            timeout=REQUESTS_TIMEOUT
        )
        r.raise_for_status()
        data = r.json().get("data", {})
        return {
            "valid":      data.get("is_valid", False),
            # expires_at == 0 means the token never expires (e.g. a System User token)
            "expires_at": data.get("expires_at", 0),
            "type":       data.get("type"),  # "USER" (a person) or "PAGE"
        }
    except Exception as e:
        logger.warning("Token health check error: %s", e)
        return {"valid": False, "expires_at": None, "type": None}


def to_page_token(token: str) -> tuple[str | None, str]:
    """
    Turn whatever token the user pasted into a Page token and save it.

    Posting to a Page needs the Page's own token. People usually copy their
    personal (user) token from Graph API Explorer instead. A Page token
    fetched with a long-lived user token never expires, so:
      short-lived user token → long-lived user token → Page token.

    Returns (page_token or None, message for the user).
    """
    creds = get_creds()
    have_app = bool(creds["app_id"] and creds["app_secret"])
    info = check_token_health(token, creds["app_id"], creds["app_secret"]) if have_app else {}

    if have_app and not info.get("valid"):
        return None, "This Facebook token has expired or was revoked. Generate a new one."
    if info.get("type") == "PAGE":
        return token, "Already a Page token."

    # A Page token only stops expiring if the user token behind it doesn't expire
    lasts = have_app and not info.get("expires_at")
    if have_app and info.get("expires_at"):  # short-lived or 60-day user token
        long_lived = _exchange_long_lived(token)
        if long_lived:
            token, lasts = long_lived, True

    page_id = creds["page_id"]
    try:
        if not page_id:
            pages = requests.get(f"{META_API}/me/accounts", params={"fields": "id,name", "access_token": token},
                                 timeout=REQUESTS_TIMEOUT).json().get("data", [])
            if len(pages) != 1:
                names = ", ".join(p["name"] for p in pages) or "none"
                return None, f"Add your Facebook Page ID so Postcraft knows which Page to use (Pages found: {names})."
            page_id = pages[0]["id"]
            _save_env_value("FACEBOOK_PAGE_ID", page_id)

        r = requests.get(
            f"{META_API}/{page_id}",
            params={"fields": "name,access_token,instagram_business_account", "access_token": token},
            timeout=REQUESTS_TIMEOUT,
        )
        data = r.json()
    except Exception as e:
        logger.warning("Page token lookup error: %s", e)
        return None, "Couldn't reach Facebook to set up the Page token. It will be retried later."

    page_token = data.get("access_token")
    if not page_token:
        logger.warning("Page token lookup failed: %s", data.get("error", {}).get("message"))
        return None, ("This account can't post to that Page. Check the Page ID, and that the token "
                      "includes the pages_manage_posts permission.")

    _save_env_value("FACEBOOK_PAGE_TOKEN", page_token)
    ig = (data.get("instagram_business_account") or {}).get("id")
    if ig and not creds["ig_id"]:
        _save_env_value("INSTAGRAM_BUSINESS_ID", ig)
    logger.info("Switched to the Page token for %s", data.get("name"))
    note = " It doesn't expire." if lasts else " Add your Meta app ID and secret so it can be made permanent."
    return page_token, f"Switched to the Page token for “{data.get('name')}”.{note}"


def ensure_token_fresh(refresh_margin_days: int = 7) -> str:
    """
    Proactively refresh the Facebook Page token before it expires.

    Call this on startup and periodically (e.g. once a day) while the agent
    is running, so posting never silently fails because of an expired
    session token. A personal (user) token is swapped for the Page token.
    If the token has *already* expired, it cannot be revived automatically:
    a new one must be generated and saved in Settings; this function logs a
    clear warning in that case.
    """
    creds = get_creds()
    token = creds["page_token"]
    if not token or not creds["app_id"] or not creds["app_secret"]:
        return token

    health = check_token_health(token, creds["app_id"], creds["app_secret"])

    if not health["valid"]:
        logger.warning(
            "Facebook page token is invalid or expired and cannot be "
            "auto-refreshed. Generate a new token in Graph API Explorer "
            "and update the Facebook Page token in Settings."
        )
        return token

    if health["type"] == "USER":
        page_token, message = to_page_token(token)
        if page_token:
            logger.info(message)
        else:
            logger.warning(message)
        return page_token or token

    expires_at = health["expires_at"]
    if not expires_at:
        return token  # never expires

    seconds_left = expires_at - time.time()
    if seconds_left < refresh_margin_days * 86400:
        logger.info(
            "Facebook token expires in %.1f day(s) — refreshing proactively...",
            seconds_left / 86400
        )
        return refresh_long_lived_token(token)

    logger.info("Facebook token healthy (%.1f day(s) left).", seconds_left / 86400)
    return token


def get_instagram_business_id(page_token: str, page_id: str) -> str | None:
    """Auto-discover Instagram Business Account ID."""
    try:
        r = requests.get(
            f"{META_API}/{page_id}",
            params={
                "fields":       "instagram_business_account,connected_instagram_account",
                "access_token": page_token,
            },
            timeout=REQUESTS_TIMEOUT
        )
        r.raise_for_status()
        data = r.json()
        ig = data.get("instagram_business_account") or data.get("connected_instagram_account")
        if ig and ig.get("id"):
            ig_id = ig["id"]
            _save_env_value("INSTAGRAM_BUSINESS_ID", ig_id)
            Secrets.clear_cache()
            logger.info("Instagram Business ID discovered: %s", ig_id)
            return ig_id
        logger.warning("Instagram Business ID not found in response")
        return None
    except Exception as e:
        logger.warning("Instagram ID discovery error: %s", e)
        return None


def _save_env_value(key: str, value: str):
    """Save a discovered or refreshed credential in the app's settings.
    Takes effect immediately, no restart needed."""
    try:
        Secrets.set(key, value)
    except Exception as e:
        logger.warning("Could not save %s: %s", key, e)


# ─────────────────────────────────────────────────────────────
#  IMAGE UPLOAD — ImgBB (required for Meta API public URLs)
# ─────────────────────────────────────────────────────────────

def upload_image_to_imgbb(image_path: str, watch_folder: str = "") -> str | None:
    """
    Upload image to ImgBB and return a public URL.
    Validates file path and size before uploading.
    """
    # Security: validate path before reading
    if watch_folder:
        valid, reason = validate_file_path(image_path, watch_folder)
        if not valid:
            logger.warning("Rejected file upload: %s — %s", image_path, reason)
            return None

    imgbb_key = Secrets.get("IMGBB_API_KEY")
    if not imgbb_key:
        logger.warning("No IMGBB_API_KEY configured")
        return None

    limiter = get_limiter("imgbb")
    if not limiter.is_allowed():
        logger.warning("ImgBB rate limit reached")
        return None

    try:
        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        r = requests.post(
            "https://api.imgbb.com/1/upload",
            data={"key": imgbb_key, "image": image_data},
            timeout=REQUESTS_TIMEOUT
        )
        r.raise_for_status()
        result = r.json()

        if result.get("success"):
            url = result["data"]["url"]
            logger.info("Image uploaded successfully")
            return url

        logger.warning("ImgBB upload failed: %s", result.get("error", {}).get("message", "unknown"))
        return None

    except Exception as e:
        logger.warning("Image upload error: %s", e)
        return None


def upload_images(image_paths: list, watch_folder: str = "") -> list:
    """Upload multiple images, return list of public URLs."""
    urls = []
    for path in image_paths:
        url = upload_image_to_imgbb(path, watch_folder)
        if url:
            urls.append(url)
        else:
            logger.warning("Skipping image (upload failed): %s", os.path.basename(path))
    return urls


# ─────────────────────────────────────────────────────────────
#  FACEBOOK POSTING
# ─────────────────────────────────────────────────────────────

def _post_single_facebook_photo(image_path: str, full_caption: str, page_token: str,
                                 page_id: str, watch_folder: str = "") -> str | None:
    """Post one photo (with caption) directly to the Page as a normal
    published post. Used both for single-image projects and as the
    fallback when the multi-photo carousel technique is unavailable."""
    image_url = upload_image_to_imgbb(image_path, watch_folder)
    if not image_url:
        return None
    r = requests.post(
        f"{META_API}/{page_id}/photos",
        data={"url": image_url, "caption": full_caption, "access_token": page_token},
        timeout=REQUESTS_TIMEOUT
    )
    data = r.json()
    ok, err = validate_meta_response(data, "fb_photo_post")
    if ok:
        logger.info("Facebook photo post published")
        return data["id"]
    logger.warning("Facebook photo failed: %s", err)
    return None


def post_to_facebook(caption: str, hashtags: str, image_paths: list,
                     page_token: str, page_id: str,
                     watch_folder: str = "") -> tuple[str | None, bool]:
    """Post to Facebook page. Returns (post_id or None, used_single_photo_fallback)."""

    # Sanitise inputs
    caption  = sanitise_caption(caption)
    hashtags = sanitise_hashtags(hashtags)
    full_caption = f"{caption}\n\n{hashtags}".strip()

    limiter = get_limiter("meta_post")
    if not limiter.is_allowed():
        logger.warning("Meta post rate limit reached")
        return None, False

    try:
        if not image_paths:
            r = requests.post(
                f"{META_API}/{page_id}/feed",
                data={"message": full_caption, "access_token": page_token},
                timeout=REQUESTS_TIMEOUT
            )
            data = r.json()
            ok, err = validate_meta_response(data, "fb_text_post")
            if ok:
                logger.info("Facebook text post published: %s", data["id"])
                return data["id"], False
            logger.warning("Facebook post failed: %s", err)
            return None, False

        elif len(image_paths) == 1:
            post_id = _post_single_facebook_photo(image_paths[0], full_caption, page_token, page_id, watch_folder)
            return post_id, False

        else:
            # Multi-image carousel (draft photos combined into one post).
            # Note: Meta restricts this technique to apps with Advanced
            # Access / full App Review — Development Mode testers get
            # "(#200) Unpublished posts must be posted to a page as the
            # page itself." If that happens, fall back to posting just
            # the main slide as a normal single photo so Facebook posting
            # still succeeds (Instagram's carousel is unaffected — it
            # uses a different, unrestricted mechanism).
            photo_ids = []
            for path in image_paths:
                image_url = upload_image_to_imgbb(path, watch_folder)
                if not image_url:
                    logger.warning(
                        "Carousel image skipped (ImgBB upload failed): %s",
                        os.path.basename(path)
                    )
                    continue
                r = requests.post(
                    f"{META_API}/{page_id}/photos",
                    data={"url": image_url, "published": "false", "access_token": page_token},
                    timeout=REQUESTS_TIMEOUT
                )
                data = r.json()
                if "id" in data:
                    photo_ids.append(data["id"])
                else:
                    logger.warning(
                        "Carousel image rejected by Facebook: %s — %s",
                        os.path.basename(path),
                        data.get("error", data)
                    )

            if not photo_ids:
                logger.warning(
                    "No photos uploaded for carousel — falling back to a "
                    "single main-slide photo post instead."
                )
                post_id = _post_single_facebook_photo(image_paths[0], full_caption, page_token, page_id, watch_folder)
                return post_id, True

            attached = [{"media_fbid": pid} for pid in photo_ids]
            r = requests.post(
                f"{META_API}/{page_id}/feed",
                json={"message": full_caption, "attached_media": attached, "access_token": page_token},
                timeout=REQUESTS_TIMEOUT
            )
            data = r.json()
            ok, err = validate_meta_response(data, "fb_carousel")
            if ok:
                logger.info("Facebook carousel published (%d slides)", len(photo_ids))
                return data["id"], False
            logger.warning("Facebook carousel failed: %s", err)
            return None, False

    except requests.exceptions.Timeout:
        logger.error("Facebook API timeout")
        return None, False
    except requests.exceptions.RequestException as e:
        logger.error("Facebook API request error: %s", e)
        return None, False
    except Exception as e:
        logger.error("Facebook posting error: %s", e)
        return None, False


# ─────────────────────────────────────────────────────────────
#  INSTAGRAM POSTING
# ─────────────────────────────────────────────────────────────

def post_to_instagram(caption: str, hashtags: str, image_paths: list,
                      page_token: str, ig_id: str,
                      watch_folder: str = "") -> str | None:
    """Post to Instagram. Returns post ID or None."""

    caption  = sanitise_caption(caption)
    hashtags = sanitise_hashtags(hashtags)
    full_caption = f"{caption}\n\n{hashtags}".strip()

    limiter = get_limiter("meta_post")
    if not limiter.is_allowed():
        logger.warning("Meta post rate limit reached")
        return None

    try:
        if not image_paths:
            logger.warning("Instagram requires at least one image")
            return None

        elif len(image_paths) == 1:
            image_url = upload_image_to_imgbb(image_paths[0], watch_folder)
            if not image_url:
                return None

            # Create container
            r = requests.post(
                f"{META_API}/{ig_id}/media",
                data={"image_url": image_url, "caption": full_caption, "access_token": page_token},
                timeout=REQUESTS_TIMEOUT
            )
            result = r.json()
            container_id = result.get("id")
            if not container_id:
                ok, err = validate_meta_response(result, "ig_container")
                logger.warning("Instagram container failed: %s", err)
                return None

            # Wait for processing
            time.sleep(3)

            # Publish
            r = requests.post(
                f"{META_API}/{ig_id}/media_publish",
                data={"creation_id": container_id, "access_token": page_token},
                timeout=REQUESTS_TIMEOUT
            )
            data = r.json()
            ok, err = validate_meta_response(data, "ig_publish")
            if ok:
                logger.info("Instagram post published")
                return data["id"]
            logger.warning("Instagram publish failed: %s", err)
            return None

        else:
            # Carousel
            item_ids = []
            for path in image_paths:
                image_url = upload_image_to_imgbb(path, watch_folder)
                if not image_url:
                    continue
                r = requests.post(
                    f"{META_API}/{ig_id}/media",
                    data={
                        "image_url":       image_url,
                        "is_carousel_item": "true",
                        "access_token":    page_token,
                    },
                    timeout=REQUESTS_TIMEOUT
                )
                data = r.json()
                if "id" in data:
                    item_ids.append(data["id"])
                time.sleep(1)

            if not item_ids:
                logger.warning("No Instagram carousel items created")
                return None

            r = requests.post(
                f"{META_API}/{ig_id}/media",
                data={
                    "media_type":   "CAROUSEL",
                    "caption":      full_caption,
                    "children":     ",".join(item_ids),
                    "access_token": page_token,
                },
                timeout=REQUESTS_TIMEOUT
            )
            carousel_id = r.json().get("id")
            if not carousel_id:
                logger.warning("Instagram carousel container failed")
                return None

            time.sleep(5)

            r = requests.post(
                f"{META_API}/{ig_id}/media_publish",
                data={"creation_id": carousel_id, "access_token": page_token},
                timeout=REQUESTS_TIMEOUT
            )
            data = r.json()
            ok, err = validate_meta_response(data, "ig_carousel_publish")
            if ok:
                logger.info("Instagram carousel published (%d slides)", len(item_ids))
                return data["id"]
            logger.warning("Instagram carousel publish failed: %s", err)
            return None

    except requests.exceptions.Timeout:
        logger.error("Instagram API timeout")
        return None
    except requests.exceptions.RequestException as e:
        logger.error("Instagram API request error: %s", e)
        return None
    except Exception as e:
        logger.error("Instagram posting error: %s", e)
        return None


# ─────────────────────────────────────────────────────────────
#  MAIN POSTER
# ─────────────────────────────────────────────────────────────

def post_project(project_id: int, platforms: tuple = ("facebook", "instagram")) -> dict:
    """Post an approved project to selected platforms."""
    import sqlite3
    from config import DATABASE_PATH
    from core.security import allowed_image_dirs
    image_dirs = allowed_image_dirs()

    creds      = get_creds()
    page_token = creds["page_token"]
    page_id    = creds["page_id"]

    if not page_token:
        logger.error("No Facebook Page token set — connect Facebook in Settings")
        return {"success": False, "error": "No page token"}

    # Load project
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        project = cursor.fetchone()
        if not project:
            conn.close()
            return {"success": False, "error": "Project not found"}

        cursor.execute("""
            SELECT file_path, file_name, sort_order
            FROM designs
            WHERE project_id = ?
            ORDER BY sort_order ASC, detected_at ASC
        """, (project_id,))
        designs = cursor.fetchall()
        conn.close()
    except Exception as e:
        logger.error("DB error loading project %s: %s", project_id, e)
        return {"success": False, "error": str(e)}

    # Validate and filter image paths
    image_paths = []
    for d in designs:
        path = d["file_path"]
        valid, reason = validate_file_path(path, image_dirs)
        if valid:
            image_paths.append(path)
        else:
            logger.warning("Skipping invalid image path: %s — %s", path, reason)

    results = {}

    if "facebook" in platforms:
        fb_id, fb_fallback = post_to_facebook(
            caption     = project["caption_facebook"] or project["caption_instagram"] or "",
            hashtags    = project["hashtags_facebook"] or "",
            image_paths = image_paths,
            page_token  = page_token,
            page_id     = page_id,
            watch_folder= image_dirs,
        )
        results["facebook"] = fb_id
        results["facebook_fallback"] = fb_fallback
        if fb_id:
            _mark_posted(project_id, "facebook", fb_id)
            if fb_fallback:
                print(f"✅ Posted to Facebook (single main image — carousel needs App Review)")
            else:
                print(f"✅ Posted to Facebook!")
        else:
            print("❌ Facebook posting failed")

    if "instagram" in platforms:
        ig_id = creds["ig_id"]
        if not ig_id:
            ig_id = get_instagram_business_id(page_token, page_id)

        if ig_id:
            ig_post_id = post_to_instagram(
                caption     = project["caption_instagram"] or "",
                hashtags    = project["hashtags_instagram"] or "",
                image_paths = image_paths,
                page_token  = page_token,
                ig_id       = ig_id,
                watch_folder= image_dirs,
            )
            results["instagram"] = ig_post_id
            if ig_post_id:
                _mark_posted(project_id, "instagram", ig_post_id)
                print(f"✅ Posted to Instagram!")
            else:
                print("❌ Instagram posting failed")
        else:
            print("⚠️  Instagram Business ID not found")
            results["instagram"] = None

    return results


def _mark_posted(project_id: int, platform: str, post_id: str):
    """Mark a project as posted."""
    import sqlite3
    from config import DATABASE_PATH
    posted_time = datetime.now().isoformat()
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        # Use whitelisted platform column — no injection possible
        platform = platform.lower().replace("-", "_")
        # Whitelist check before any DB operation - prevents SQL injection
        allowed_platforms = {"facebook": "posted_facebook", "instagram": "posted_instagram", "tiktok": "posted_tiktok"}
        if platform not in allowed_platforms:
            logger.warning("Invalid platform rejected: %s", platform)
            return
        column = allowed_platforms[platform]
        # Use pre-validated column name — no f-string injection possible
        # The post ID is what lets Postcraft look the post up later for its results
        statements = {
            "facebook":  "UPDATE projects SET posted_facebook = ?, posted_facebook_id = ?, status = 'posted' WHERE id = ?",
            "instagram": "UPDATE projects SET posted_instagram = ?, posted_instagram_id = ?, status = 'posted' WHERE id = ?",
            "tiktok":    "UPDATE projects SET posted_tiktok = ?, posted_tiktok_id = ?, status = 'posted' WHERE id = ?",
        }
        cursor.execute(statements[platform], (posted_time, str(post_id), project_id))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.warning("Could not mark as posted: %s", e)
