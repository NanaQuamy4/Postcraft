# ============================================================
#  DESIGN AGENT — Real-Time Instagram Insights
#  Replaces the static Tue/Wed/Thu 7PM guess with live data:
#   1. Your own recent posts' actual reach/engagement by day+hour
#   2. Instagram's "online_followers" audience insight (when YOUR
#      followers are actually on the app, refreshed daily by Meta)
#   3. Falls back to a sane default ONLY if neither is available yet
#      (brand new account, <100 followers, or <3 posts of history)
# ============================================================

import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta

import requests

from core.meta_poster import META_API, REQUESTS_TIMEOUT, get_creds

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 6 * 3600  # Meta only updates online_followers ~once/day anyway
_cache = {"ts": 0, "online_by_hour": None, "history": None}

# Used only when the account has no usable data yet
FALLBACK_BEST_DAYS = [1, 2, 3]   # Tue, Wed, Thu
FALLBACK_BEST_HOUR = 19          # 7PM


def _get_online_followers(ig_id: str, token: str) -> dict | None:
    """hour(0-23, local to the account) -> avg followers online that hour.
    Requires an IG Business/Creator account with 100+ followers, or Meta
    returns an empty payload (not an error)."""
    try:
        r = requests.get(
            f"{META_API}/{ig_id}/insights",
            params={"metric": "online_followers", "period": "lifetime", "access_token": token},
            timeout=REQUESTS_TIMEOUT,
        )
        r.raise_for_status()
        data = r.json().get("data", [])
        if not data:
            return None
        values = data[0].get("values", [])
        if not values:
            return None
        latest = values[-1].get("value", {})
        if not latest:
            return None
        return {int(h): float(v) for h, v in latest.items()}
    except Exception as e:
        logger.warning("online_followers fetch failed (needs 100+ followers): %s", e)
        return None


def _get_recent_media_performance(ig_id: str, token: str, limit: int = 12) -> list:
    """Last `limit` IG posts with real reach + total_interactions, tagged
    with the weekday/hour they were actually published at."""
    try:
        r = requests.get(
            f"{META_API}/{ig_id}/media",
            params={"fields": "id,timestamp", "limit": limit, "access_token": token},
            timeout=REQUESTS_TIMEOUT,
        )
        r.raise_for_status()
        media_list = r.json().get("data", [])
        results = []
        refused = 0
        for m in media_list:
            mid = m["id"]
            try:
                ir = requests.get(
                    f"{META_API}/{mid}/insights",
                    params={"metric": "reach,total_interactions", "access_token": token},
                    timeout=REQUESTS_TIMEOUT,
                )
                ir.raise_for_status()
                metrics = {d["name"]: d["values"][0]["value"] for d in ir.json().get("data", [])}
            except Exception:
                metrics = {}
            if not metrics:
                # No stats (usually a missing permission): don't count it as a post with zero reach
                refused += 1
                continue
            # Local time, so the best hour matches the clock the schedule uses
            ts = datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00")).astimezone()
            results.append({
                "id": mid,
                "timestamp": ts,
                "weekday": ts.weekday(),
                "hour": ts.hour,
                "reach": metrics.get("reach", 0),
                "engagement": metrics.get("total_interactions", 0),
            })
        if refused:
            logger.warning("Instagram didn't share stats for %d of %d posts. Reconnect Facebook with the "
                           "instagram_manage_insights permission.", refused, len(media_list))
        return results
    except Exception as e:
        logger.warning("recent media performance fetch failed: %s", e)
        return []


def _refresh_cache(force: bool = False):
    now = time.time()
    if not force and (now - _cache["ts"]) < CACHE_TTL_SECONDS:
        return
    creds = get_creds()
    ig_id, token = creds.get("ig_id"), creds.get("page_token")
    if not ig_id or not token:
        return
    _cache["online_by_hour"] = _get_online_followers(ig_id, token)
    _cache["history"] = _get_recent_media_performance(ig_id, token)
    _cache["ts"] = now


def best_hour_from_audience() -> int | None:
    """Hour with the most of YOUR followers online, per live Instagram data."""
    _refresh_cache()
    hours = _cache.get("online_by_hour")
    if not hours:
        return None
    return max(hours, key=hours.get)


def best_slot_from_history(min_posts: int = 3):
    """(weekday, hour) that historically got YOUR best reach + engagement.
    Returns None until there's enough real history to trust (min_posts)."""
    _refresh_cache()
    history = _cache.get("history") or []
    if len(history) < min_posts:
        return None
    scored = defaultdict(list)
    for post in history:
        # engagement weighted higher than raw reach — it's the stronger signal
        score = post["reach"] + post["engagement"] * 3
        scored[(post["weekday"], post["hour"])].append(score)
    if not scored:
        return None
    avg_scores = {k: sum(v) / len(v) for k, v in scored.items()}
    return max(avg_scores, key=avg_scores.get)


def get_smart_slot(after: datetime) -> tuple:
    """
    Returns (slot_datetime, human_reason). Priority:
      1. Best (weekday, hour) from YOUR own posts' actual reach/engagement
         — the strongest signal because it's real outcomes, not a guess.
      2. Best hour from Instagram's live "followers online" data, if you
         don't have post history yet.
      3. Static Tue/Wed/Thu 7PM — only as a last resort, before you have
         enough data (100+ followers / 3+ posted+measured posts).
    """
    _refresh_cache()
    history_slot = best_slot_from_history()
    audience_hour = best_hour_from_audience()

    if history_slot:
        weekday, hour = history_slot
        n = len(_cache["history"])
        reason = f"real analysis of your last {n} posts' actual reach & engagement"
    elif audience_hour is not None:
        weekday, hour = None, audience_hour
        reason = "live data on when your followers are currently online"
    else:
        weekday, hour = FALLBACK_BEST_DAYS[0], FALLBACK_BEST_HOUR
        reason = "default slot — not enough data yet (need 100+ followers or 3+ measured posts for real analysis)"

    candidate = after.replace(
        hour=hour if hour is not None else FALLBACK_BEST_HOUR,
        minute=0, second=0, microsecond=0,
    )
    if candidate <= after:
        candidate += timedelta(days=1)
    if weekday is not None:
        for _ in range(14):
            if candidate.weekday() == weekday and candidate > after:
                break
            candidate += timedelta(days=1)
    return candidate, reason
