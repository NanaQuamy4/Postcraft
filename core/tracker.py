# ============================================================
#  DESIGN AGENT — Post Tracker
#  Keeps a record of every design and its posting status
# ============================================================

import hashlib
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta

from config import DATABASE_PATH

logger = logging.getLogger(__name__)

_DB_LOCK = threading.Lock()
_SQLITE_TIMEOUT = 30


def _connect(row_factory=None):
    """Open SQLite with busy timeout so concurrent writes can wait."""
    conn = sqlite3.connect(DATABASE_PATH, timeout=_SQLITE_TIMEOUT)
    conn.execute(f"PRAGMA busy_timeout={_SQLITE_TIMEOUT * 1000}")
    if row_factory:
        conn.row_factory = row_factory
    return conn


@contextmanager
def db_conn(row_factory=None):
    """Serialize DB access within one agent process."""
    with _DB_LOCK:
        conn = _connect(row_factory=row_factory)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db():
    """Create the database and tables if they don't exist."""
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    with db_conn() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS designs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL,
                file_hash TEXT NOT NULL UNIQUE,
                file_name TEXT NOT NULL,
                detected_at TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                ai_analysis TEXT,
                caption_instagram TEXT,
                caption_tiktok TEXT,
                caption_facebook TEXT,
                hashtags TEXT,
                suggested_tags TEXT,
                posted_instagram TEXT,
                posted_tiktok TEXT,
                posted_facebook TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                project_type TEXT,
                display_mode TEXT,
                display_mode_reason TEXT,
                content_match_evidence TEXT,
                post_caption_hint TEXT,
                grouping_confidence TEXT,
                created_at TEXT NOT NULL,
                status TEXT DEFAULT 'ready'
            )
        """)
        _ensure_columns(cursor)

    logger.info("Database ready")
    print("✅ Database ready.")


def _ensure_columns(cursor):
    """Add new columns to existing databases without losing data."""
    cursor.execute("PRAGMA table_info(designs)")
    existing = {row[1] for row in cursor.fetchall()}
    for column in (
        "hashtags_instagram", "hashtags_tiktok", "hashtags_facebook", "hashtag_strategy",
        "tiktok_hook", "tiktok_content_type", "tiktok_carousel_plan",
        "instagram_hook", "instagram_content_type", "instagram_carousel_plan", "instagram_story_idea",
        "project_id", "sort_order", "project_client", "project_type", "visual_signature", "order_label",
        "event_name", "theme", "sequence_hint", "event_date", "flyer_content", "flyer_purpose",
    ):
        if column not in existing:
            # Column name comes from hardcoded tuple above — not user input, safe
            safe_columns = {
                "hashtags_instagram", "hashtags_tiktok", "hashtags_facebook", "hashtag_strategy",
                "tiktok_hook", "tiktok_content_type", "tiktok_carousel_plan",
                "instagram_hook", "instagram_content_type", "instagram_carousel_plan", "instagram_story_idea",
                "project_id", "sort_order", "project_client", "project_type", "visual_signature", "order_label",
                "event_name", "theme", "sequence_hint", "event_date", "flyer_content", "flyer_purpose",
            }
            if column in safe_columns:  # Extra guard even though source is internal
                cursor.execute("ALTER TABLE designs ADD COLUMN " + column + " TEXT")

    cursor.execute("PRAGMA table_info(projects)")
    project_cols = {row[1] for row in cursor.fetchall()}

    # All columns the projects table needs
    project_new_cols = [
        "content_match_evidence",
        "caption_instagram", "caption_tiktok", "caption_facebook",
        "hashtags_instagram", "hashtags_tiktok", "hashtags_facebook",
        "suggested_tags", "story_idea", "best_post_time",
        "carousel_intro_text", "repurpose_plan",
        "hook_instagram", "hook_tiktok",
        "scheduled_time", "posted_facebook", "posted_instagram", "posted_tiktok",
        "posted_facebook_id", "posted_instagram_id", "posted_tiktok_id",
        "approved_at", "post_error",
    ]
    safe_project_cols = set(project_new_cols)
    for col in project_new_cols:
        if col not in project_cols and col in safe_project_cols:
            cursor.execute("ALTER TABLE projects ADD COLUMN " + col + " TEXT")


def get_file_hash(file_path):
    """Generate a unique fingerprint for a file so we never double-post."""
    hasher = hashlib.md5()
    with open(file_path, "rb") as f:
        hasher.update(f.read())
    return hasher.hexdigest()


def is_already_tracked(file_path):
    """Check if this exact file has been seen before."""
    try:
        file_hash = get_file_hash(file_path)
        with db_conn() as conn:
            row = conn.execute(
                "SELECT id FROM designs WHERE file_hash = ?", (file_hash,)
            ).fetchone()
        return row is not None
    except Exception as e:
        logger.warning("Error checking file: %s", e)
        return False


def get_unanalyzed_design_id(file_path):
    """ID of a design that was added but never analyzed (upload queued, or analysis failed), else None."""
    try:
        file_hash = get_file_hash(file_path)
        with db_conn() as conn:
            row = conn.execute(
                "SELECT id FROM designs WHERE file_hash = ? AND status = 'pending' AND ai_analysis IS NULL",
                (file_hash,),
            ).fetchone()
        return row[0] if row else None
    except Exception as e:
        logger.warning("Error checking file: %s", e)
        return None


def find_design_by_hash(file_hash):
    with db_conn(row_factory=sqlite3.Row) as conn:
        row = conn.execute("SELECT id, file_name FROM designs WHERE file_hash = ?", (file_hash,)).fetchone()
    return dict(row) if row else None


def list_designs_with_projects(limit=200):
    """Newest designs first, with their project's name and status (for the Bucket)."""
    with db_conn(row_factory=sqlite3.Row) as conn:
        rows = conn.execute("""
            SELECT d.id, d.file_path, d.file_name, d.detected_at, d.status, d.ai_analysis IS NOT NULL AS analyzed,
                   d.project_id, p.name AS project_name, p.status AS project_status
            FROM designs d LEFT JOIN projects p ON p.id = d.project_id
            ORDER BY d.detected_at DESC, d.id DESC
            LIMIT ?
        """, (limit,)).fetchall()
    return [dict(r) for r in rows]


def delete_design(design_id):
    with db_conn() as conn:
        conn.execute("DELETE FROM designs WHERE id = ?", (design_id,))


def add_design(file_path):
    """Add a new design to the tracker with 'pending' status."""
    try:
        file_hash = get_file_hash(file_path)
        file_name = os.path.basename(file_path)
        detected_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with db_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO designs (file_path, file_hash, file_name, detected_at, status)
                VALUES (?, ?, ?, ?, 'pending')
            """, (file_path, file_hash, file_name, detected_at))
            design_id = cursor.lastrowid

        logger.info("New design tracked: %s (ID: %s)", file_name, design_id)
        print(f"📁 New design tracked: {file_name} (ID: {design_id})")
        return design_id
    except sqlite3.IntegrityError:
        logger.info("Already in database (hash): %s", os.path.basename(file_path))
        return None
    except Exception as e:
        logger.warning("Error adding design: %s", e)
        return None


def update_analysis(
    design_id,
    analysis,
    caption_ig,
    caption_tt,
    caption_fb,
    hashtags_ig,
    hashtags_tt,
    hashtags_fb,
    hashtag_strategy,
    tags,
    tiktok_hook="",
    tiktok_content_type="",
    tiktok_carousel_plan="",
    instagram_hook="",
    instagram_content_type="",
    instagram_carousel_plan="",
    instagram_story_idea="",
    project_client="",
    project_type="",
    visual_signature="",
    event_name="",
    theme="",
    sequence_hint="",
    event_date="",
    flyer_content="",
    flyer_purpose="",
):
    """Save the AI-generated captions and analysis for a design."""
    combined_hashtags = f"IG: {hashtags_ig} | TT: {hashtags_tt} | FB: {hashtags_fb}"
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        UPDATE designs
        SET ai_analysis = ?,
            caption_instagram = ?,
            caption_tiktok = ?,
            caption_facebook = ?,
            hashtags = ?,
            hashtags_instagram = ?,
            hashtags_tiktok = ?,
            hashtags_facebook = ?,
            hashtag_strategy = ?,
            suggested_tags = ?,
            tiktok_hook = ?,
            tiktok_content_type = ?,
            tiktok_carousel_plan = ?,
            instagram_hook = ?,
            instagram_content_type = ?,
            instagram_carousel_plan = ?,
            instagram_story_idea = ?,
            project_client = ?,
            project_type = ?,
            visual_signature = ?,
            event_name = ?,
            theme = ?,
            sequence_hint = ?,
            event_date = ?,
            flyer_content = ?,
            flyer_purpose = ?,
            status = 'ready'
        WHERE id = ?
    """, (
        analysis, caption_ig, caption_tt, caption_fb,
        combined_hashtags, hashtags_ig, hashtags_tt, hashtags_fb,
        hashtag_strategy, tags,
        tiktok_hook, tiktok_content_type, tiktok_carousel_plan,
        instagram_hook, instagram_content_type, instagram_carousel_plan, instagram_story_idea,
        project_client, project_type, visual_signature,
        event_name, theme, sequence_hint,
        event_date, flyer_content, flyer_purpose,
        design_id,
    ))
    logger.info("AI captions saved for design ID: %s", design_id)
    print(f"✅ AI captions saved for design ID: {design_id}")


def _row_to_dict(row):
    if row is None:
        return None
    if isinstance(row, sqlite3.Row):
        return dict(row)
    columns = [
        "id", "file_path", "file_hash", "file_name", "detected_at", "status",
        "ai_analysis", "caption_instagram", "caption_tiktok", "caption_facebook",
        "hashtags", "suggested_tags", "posted_instagram", "posted_tiktok", "posted_facebook",
    ]
    return dict(zip(columns, row))


def get_design(design_id):
    """Fetch a single design as a dict."""
    with db_conn(row_factory=sqlite3.Row) as conn:
        row = conn.execute("SELECT * FROM designs WHERE id = ?", (design_id,)).fetchone()
    return dict(row) if row else None


def get_designs_by_ids(design_ids):
    """Fetch multiple designs by ID."""
    if not design_ids:
        return []
    placeholders = ",".join("?" * len(design_ids))
    with db_conn(row_factory=sqlite3.Row) as conn:
        rows = conn.execute(
            f"SELECT * FROM designs WHERE id IN ({placeholders}) ORDER BY detected_at",
            design_ids,
        ).fetchall()
    return [dict(r) for r in rows]


def get_ungrouped_recent(minutes):
    """Get analyzed designs with no project, detected within the lookback window."""
    cutoff = (datetime.now() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    with db_conn(row_factory=sqlite3.Row) as conn:
        rows = conn.execute("""
            SELECT * FROM designs
            WHERE project_id IS NULL
              AND status IN ('ready', 'pending')
              AND detected_at >= ?
            ORDER BY detected_at
        """, (cutoff,)).fetchall()
    return [dict(r) for r in rows]


def create_project(name, project_type, display_mode, display_mode_reason,
                   post_caption_hint, grouping_confidence, content_match_evidence=""):
    """Create a project group for related designs."""
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO projects (name, project_type, display_mode, display_mode_reason,
                                  content_match_evidence, post_caption_hint, grouping_confidence,
                                  created_at, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ready')
        """, (name, project_type, display_mode, display_mode_reason,
              content_match_evidence, post_caption_hint, grouping_confidence, created_at))
        project_id = cursor.lastrowid
    logger.info("Created project '%s' (ID: %s)", name, project_id)
    return project_id


def assign_designs_to_project(project_id, ordered_designs):
    """
    Assign designs to a project with sort order.
    ordered_designs: list of {"design_id": int, "order_label": str}
    """
    with db_conn() as conn:
        cursor = conn.cursor()
        for sort_order, item in enumerate(ordered_designs, start=1):
            cursor.execute("""
                UPDATE designs
                SET project_id = ?, sort_order = ?, order_label = ?
                WHERE id = ?
            """, (project_id, sort_order, item.get("order_label", ""), item["design_id"]))
    logger.info("Assigned %s designs to project ID %s", len(ordered_designs), project_id)


def get_all_projects():
    """Get all projects with their designs, ordered for scheduling."""
    with db_conn(row_factory=sqlite3.Row) as conn:
        projects = conn.execute(
            "SELECT * FROM projects ORDER BY created_at DESC"
        ).fetchall()
        result = []
        for project in projects:
            designs = conn.execute("""
                SELECT * FROM designs WHERE project_id = ?
                ORDER BY sort_order, detected_at
            """, (project["id"],)).fetchall()
            result.append({"project": dict(project), "designs": [dict(d) for d in designs]})
    return result


def get_project(project_id):
    """Get one project with ordered designs."""
    with db_conn(row_factory=sqlite3.Row) as conn:
        project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not project:
            return None
        designs = conn.execute("""
            SELECT * FROM designs WHERE project_id = ?
            ORDER BY sort_order, detected_at
        """, (project_id,)).fetchall()
    return {"project": dict(project), "designs": [dict(d) for d in designs]}


def get_pending_designs():
    """Get all designs that have been analyzed but not yet posted."""
    with db_conn() as conn:
        rows = conn.execute("SELECT * FROM designs WHERE status = 'ready'").fetchall()
    return rows


def get_all_designs():
    """Get every design in the database."""
    with db_conn() as conn:
        rows = conn.execute("SELECT * FROM designs ORDER BY detected_at DESC").fetchall()
    return rows


def mark_posted(design_id, platform):
    """Mark a design as posted on a specific platform."""
    posted_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # Whitelist platform to prevent SQL injection via column name
    platform_cols = {"facebook": "posted_facebook", "instagram": "posted_instagram", "tiktok": "posted_tiktok"}
    if platform not in platform_cols:
        logger.warning("Invalid platform in mark_posted: %s", platform)
        return
    sql = {
        "facebook":  "UPDATE designs SET posted_facebook = ?, status = 'posted' WHERE id = ?",
        "instagram": "UPDATE designs SET posted_instagram = ?, status = 'posted' WHERE id = ?",
        "tiktok":    "UPDATE designs SET posted_tiktok = ?, status = 'posted' WHERE id = ?",
    }
    with db_conn() as conn:
        conn.execute(sql[platform], (posted_time, design_id))
    logger.info("Marked as posted on %s: design ID %s", platform, design_id)
    print(f"✅ Marked as posted on {platform}: design ID {design_id}")


def update_project_caption(project_id, caption_data):
    """Save the unified group caption to the project record."""
    import json
    try:
        with db_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE projects SET
                    caption_instagram     = ?,
                    caption_tiktok        = ?,
                    caption_facebook      = ?,
                    hashtags_instagram    = ?,
                    hashtags_tiktok       = ?,
                    hashtags_facebook     = ?,
                    suggested_tags        = ?,
                    story_idea            = ?,
                    best_post_time        = ?,
                    carousel_intro_text   = ?,
                    repurpose_plan        = ?,
                    hook_instagram        = ?,
                    hook_tiktok           = ?
                WHERE id = ?
            """, (
                caption_data.get("project_caption_instagram", ""),
                caption_data.get("project_caption_tiktok", ""),
                caption_data.get("project_caption_facebook", ""),
                caption_data.get("project_hashtags_instagram", ""),
                caption_data.get("project_hashtags_tiktok", ""),
                caption_data.get("project_hashtags_facebook", ""),
                ", ".join(caption_data.get("project_suggested_tags", [])),
                caption_data.get("project_story_idea", ""),
                caption_data.get("project_best_post_time", "7PM"),
                caption_data.get("project_carousel_intro_text", ""),
                json.dumps(caption_data.get("project_repurpose_plan", [])),
                caption_data.get("project_hook_instagram", ""),
                caption_data.get("project_hook_tiktok", ""),
                project_id,
            ))
        logger.info("Group caption saved for project ID: %s", project_id)
    except Exception as e:
        logger.warning("Could not save group caption: %s", e)
