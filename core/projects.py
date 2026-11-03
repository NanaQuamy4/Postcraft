# ============================================================
#  POSTCRAFT — Projects
#  The one place a project's state changes. The Review page,
#  the scheduler and Telegram all go through here.
#
#  ready ──approve──▶ approved ──(due)──▶ posting ──▶ posted
#    ▲  ◀─unschedule──┘                       └──────▶ failed
#    └──restore── rejected ◀──reject── (ready / approved / failed)
#  failed can be approved again (retry) or rejected.
#  Times are naive local ISO strings ("2026-11-04T19:00:00").
# ============================================================

import json
import logging
import sqlite3
from datetime import datetime, timedelta

from core.tracker import db_conn

logger = logging.getLogger(__name__)

STATUSES = ("ready", "approved", "posting", "posted", "failed", "rejected")

# Fields the user may edit before a project is posted
EDITABLE = (
    "name",
    "caption_instagram", "hashtags_instagram", "hook_instagram",
    "caption_tiktok", "hashtags_tiktok", "hook_tiktok",
    "caption_facebook", "hashtags_facebook",
    "carousel_intro_text", "story_idea",
)
_EDITABLE_WHEN = ("ready", "approved", "failed")

# A post that was due while Postcraft was closed goes out late, unless it's
# this late: then it waits for the user rather than appearing out of nowhere.
MISSED_AFTER = timedelta(hours=6)


class ProjectError(Exception):
    """A change that isn't allowed, with a message for the user."""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _row(project_id: int) -> dict:
    with db_conn(row_factory=sqlite3.Row) as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise ProjectError("This project doesn't exist anymore.")
    return dict(row)


def _slides(conn, project_ids: list[int]) -> dict[int, list[dict]]:
    if not project_ids:
        return {}
    marks = ",".join("?" * len(project_ids))
    rows = conn.execute(
        f"SELECT id, project_id, file_name, order_label FROM designs WHERE project_id IN ({marks}) "
        "ORDER BY CAST(sort_order AS INTEGER), detected_at, id",
        project_ids,
    ).fetchall()
    out: dict[int, list[dict]] = {}
    for r in rows:
        # project_id is a TEXT column in older databases, so normalise it
        out.setdefault(int(r["project_id"]), []).append(
            {"design_id": r["id"], "name": r["file_name"], "label": r["order_label"] or ""})
    return out


def _summary(p: dict, slides: list[dict]) -> dict:
    return {
        "id": p["id"],
        "name": p["name"],
        "type": p["project_type"] or "",
        "status": p["status"] or "ready",
        "created_at": p["created_at"],
        "scheduled_time": p["scheduled_time"],
        "approved_at": p.get("approved_at"),
        "posted_facebook": p["posted_facebook"],
        "posted_instagram": p["posted_instagram"],
        "post_error": p.get("post_error"),
        "slides": slides,
        "caption_preview": (p["caption_instagram"] or p["caption_facebook"] or "")[:160],
    }


def list_projects(statuses: tuple[str, ...] | None = None, limit: int = 200) -> list[dict]:
    with db_conn(row_factory=sqlite3.Row) as conn:
        if statuses:
            marks = ",".join("?" * len(statuses))
            rows = conn.execute(f"SELECT * FROM projects WHERE COALESCE(status,'ready') IN ({marks}) "
                                "ORDER BY created_at DESC, id DESC LIMIT ?", (*statuses, limit)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)).fetchall()
        projects = [dict(r) for r in rows]
        slides = _slides(conn, [p["id"] for p in projects])
    return [_summary(p, slides.get(p["id"], [])) for p in projects]


def get_project(project_id: int) -> dict:
    p = _row(project_id)
    with db_conn(row_factory=sqlite3.Row) as conn:
        slides = _slides(conn, [project_id]).get(project_id, [])
    try:
        repurpose = json.loads(p["repurpose_plan"] or "[]")
    except (TypeError, ValueError):
        repurpose = [p["repurpose_plan"]] if p["repurpose_plan"] else []
    return {
        **_summary(p, slides),
        "display_mode": p["display_mode"] or "",
        "why_grouped": p["content_match_evidence"] or p["display_mode_reason"] or "",
        "posted_facebook_id": p["posted_facebook_id"],
        "posted_instagram_id": p["posted_instagram_id"],
        "content": {k: p[k] or "" for k in EDITABLE},
        "suggested_tags": p["suggested_tags"] or "",
        "best_post_time": p["best_post_time"] or "",
        "repurpose_plan": repurpose if isinstance(repurpose, list) else [str(repurpose)],
        "editable": (p["status"] or "ready") in _EDITABLE_WHEN,
    }


def update_content(project_id: int, changes: dict) -> dict:
    p = _row(project_id)
    if (p["status"] or "ready") not in _EDITABLE_WHEN:
        raise ProjectError("Posted projects can't be edited.")
    fields = {k: str(v) for k, v in changes.items() if k in EDITABLE and v is not None}
    if "name" in fields and not fields["name"].strip():
        raise ProjectError("The project needs a name.")
    if fields:
        sets = ", ".join(f"{k} = ?" for k in fields)  # keys come from EDITABLE only
        with db_conn() as conn:
            conn.execute(f"UPDATE projects SET {sets} WHERE id = ?", (*fields.values(), project_id))
    return get_project(project_id)


def _set_status(project_id: int, allowed_from: tuple[str, ...], status: str, **extra) -> dict:
    p = _row(project_id)
    current = p["status"] or "ready"
    if current not in allowed_from:
        raise ProjectError({
            "posting": "This project is being posted right now.",
            "posted": "This project has already been posted.",
            "rejected": "This project was rejected. Restore it first.",
            "approved": "This project is already scheduled.",
        }.get(current, f"This can't be done while the project is {current}."))
    cols = {"status": status, **extra}
    sets = ", ".join(f"{k} = ?" for k in cols)  # keys are fixed in this module
    with db_conn() as conn:
        conn.execute(f"UPDATE projects SET {sets} WHERE id = ?", (*cols.values(), project_id))
    logger.info("Project %s: %s → %s", project_id, current, status)
    return get_project(project_id)


def approve(project_id: int, when: datetime | None = None) -> dict:
    """Schedule a project. No time means the suggested slot; a past time means as soon as possible."""
    p = _row(project_id)
    if not (p["caption_instagram"] or p["caption_facebook"] or "").strip():
        raise ProjectError("Add a caption before scheduling this project.")
    if when is None:
        from core.scheduling import next_best_slot
        when = next_best_slot()
    return _set_status(project_id, ("ready", "approved", "failed"), "approved",
                       scheduled_time=when.replace(microsecond=0).isoformat(),
                       approved_at=_now(), post_error=None)


def unschedule(project_id: int) -> dict:
    return _set_status(project_id, ("approved",), "ready", scheduled_time=None)


def reject(project_id: int) -> dict:
    return _set_status(project_id, ("ready", "approved", "failed"), "rejected", scheduled_time=None)


def restore(project_id: int) -> dict:
    return _set_status(project_id, ("rejected",), "ready")


# ------------------------------------------------------------
#  Used by the scheduler
# ------------------------------------------------------------

def recover_interrupted() -> None:
    """Postcraft stopped mid-post: don't post again blindly, it may have gone out."""
    with db_conn() as conn:
        n = conn.execute(
            "UPDATE projects SET status = 'failed', post_error = ? WHERE status = 'posting'",
            ("Postcraft stopped while this was posting. Check your Page and Instagram before trying again.",),
        ).rowcount
    if n:
        logger.warning("%d project(s) were interrupted while posting", n)


def claim_due() -> list[int]:
    """Mark due projects as posting and return their IDs. Ones overdue by more
    than MISSED_AFTER are failed instead, so they wait for the user."""
    now = datetime.now()
    claimed = []
    with db_conn(row_factory=sqlite3.Row) as conn:
        rows = conn.execute(
            "SELECT id, scheduled_time FROM projects WHERE status = 'approved' AND scheduled_time <= ?",
            (now.isoformat(timespec="seconds"),),
        ).fetchall()
        for r in rows:
            due = datetime.fromisoformat(r["scheduled_time"])
            if now - due > MISSED_AFTER:
                conn.execute(
                    "UPDATE projects SET status = 'failed', post_error = ? WHERE id = ? AND status = 'approved'",
                    (f"Postcraft wasn't running at the scheduled time ({due.strftime('%d %b %H:%M')}). "
                     "Pick a new time.", r["id"]))
                continue
            # The status check makes this safe if two checks ever overlap
            if conn.execute("UPDATE projects SET status = 'posting' WHERE id = ? AND status = 'approved'",
                            (r["id"],)).rowcount:
                claimed.append(r["id"])
    return claimed


def finish_post(project_id: int, results: dict) -> dict:
    """Record what posting achieved. results comes from meta_poster.post_project."""
    problems = []
    if results.get("error"):
        problems.append(str(results["error"]))
    if "facebook" in results and not results.get("facebook"):
        problems.append("Facebook didn't accept the post")
    if "instagram" in results and not results.get("instagram"):
        problems.append("Instagram didn't accept the post (or isn't connected)")
    posted = bool(results.get("facebook") or results.get("instagram"))
    error = ". ".join(problems) + ". Details are in logs/agent.log." if problems else None
    with db_conn() as conn:
        conn.execute("UPDATE projects SET status = ?, post_error = ? WHERE id = ?",
                     ("posted" if posted else "failed", error, project_id))
    return get_project(project_id)


# ------------------------------------------------------------
#  Activity feed for Home
# ------------------------------------------------------------

def activity(limit: int = 30) -> list[dict]:
    """Recent events, newest first, built from project timestamps."""
    events = []
    for p in list_projects(limit=100):
        n = len(p["slides"])
        first = p["slides"][0]["design_id"] if p["slides"] else None
        base = {"project_id": p["id"], "project": p["name"], "design_id": first, "slides": n}
        if p["created_at"]:
            events.append({**base, "kind": "ready", "time": p["created_at"]})
        if p["status"] == "approved" and p["scheduled_time"]:
            events.append({**base, "kind": "scheduled", "time": p.get("approved_at") or p["created_at"],
                           "at": p["scheduled_time"]})
        for platform in ("facebook", "instagram"):
            if p[f"posted_{platform}"]:
                events.append({**base, "kind": "posted", "platform": platform, "time": p[f"posted_{platform}"]})
        if p["status"] == "failed":
            events.append({**base, "kind": "failed", "time": p["scheduled_time"] or p["created_at"],
                           "error": p.get("post_error")})
        if p["status"] == "rejected":
            events.append({**base, "kind": "rejected", "time": p["created_at"]})
    events.sort(key=lambda e: e["time"] or "", reverse=True)
    return events[:limit]
