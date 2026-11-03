# ============================================================
#  POSTCRAFT — Settings Store
#  Every user-changeable setting lives here, saved in the app
#  database. Secrets (API keys, tokens) are encrypted at rest.
#
#  Lookup order for a setting:
#    1. Value saved in the app (setup wizard / Settings page)
#    2. Environment / .env file (older installs, servers)
#    3. Built-in default
#
#  Values are read at call time, so changes made in the app
#  take effect without restarting the engine.
# ============================================================

import logging
import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken

from config import DATA_DIR, DATABASE_PATH

logger = logging.getLogger(__name__)

KEY_PATH = os.path.join(DATA_DIR, "secret.key")


@dataclass(frozen=True)
class Setting:
    key: str
    group: str
    label: str
    default: str = ""
    secret: bool = False
    kind: str = "text"      # text | int | list (comma-separated)
    help: str = ""


# ------------------------------------------------------------
#  SCHEMA — the single list of settings. The setup wizard and
#  Settings page are built from this, so adding a setting here
#  is enough for it to appear in the app.
# ------------------------------------------------------------
SCHEMA = [
    # Brand
    Setting("BRAND_NAME", "brand", "Brand name"),
    Setting("BRAND_NICHE", "brand", "What you do", "Graphic Designer"),
    Setting("BRAND_LOCATION", "brand", "Home base", help="City and country, e.g. Kumasi, Ghana"),
    Setting("BRAND_INSTAGRAM", "brand", "Instagram handle", help="e.g. @yourhandle"),
    Setting("BRAND_TIKTOK", "brand", "TikTok handle"),
    Setting("BRAND_FACEBOOK", "brand", "Facebook Page name"),
    Setting("BRAND_TONE", "brand", "Tone of voice", "creative, professional, engaging"),
    Setting("TARGET_AUDIENCE", "brand", "Who your posts should reach",
            "Global — the worldwide design community and potential clients in any country"),

    # AI providers
    Setting("GEMINI_API_KEY", "ai", "Google Gemini key", secret=True,
            help="Free key at https://aistudio.google.com/apikey"),
    Setting("GROQ_API_KEY", "ai", "Groq key", secret=True, help="Backup provider"),
    Setting("OPENROUTER_API_KEY", "ai", "OpenRouter key", secret=True, help="Backup provider"),
    Setting("GEMINI_MODEL", "ai", "Gemini models", "gemini-flash-lite-latest,gemini-flash-latest",
            kind="list", help="Tried in order until one answers"),
    Setting("GROQ_VISION_MODEL", "ai", "Groq vision model", "qwen/qwen3.8-27b",
            help="Must accept images. List: https://console.groq.com/docs/models"),
    Setting("GROQ_TEXT_MODEL", "ai", "Groq text model", "openai/gpt-oss-120b"),
    Setting("OPENROUTER_MODEL", "ai", "OpenRouter model", "google/gemini-2.5-flash"),

    # Posting (Meta)
    Setting("META_APP_ID", "meta", "Meta app ID"),
    Setting("META_APP_SECRET", "meta", "Meta app secret", secret=True),
    Setting("FACEBOOK_PAGE_ID", "meta", "Facebook Page ID"),
    Setting("FACEBOOK_PAGE_TOKEN", "meta", "Facebook Page token", secret=True),
    Setting("INSTAGRAM_BUSINESS_ID", "meta", "Instagram Business ID",
            help="Found automatically from your Facebook Page"),
    Setting("IMGBB_API_KEY", "meta", "ImgBB key", secret=True,
            help="Hosts images so Instagram can fetch them"),

    # Telegram (optional alerts)
    Setting("TELEGRAM_BOT_TOKEN", "telegram", "Telegram bot token", secret=True),
    Setting("TELEGRAM_CHAT_ID", "telegram", "Telegram chat ID",
            help="Filled in automatically when you send /start to your bot"),

    # Engine
    Setting("WATCH_FOLDER", "engine", "Also watch a folder on this computer",
            help="Optional. Leave blank to use only the Bucket"),
    Setting("PROJECT_BATCH_WINDOW_SECONDS", "engine", "Group designs dropped within (seconds)", "12", kind="int"),
    Setting("PROJECT_GROUPING_LOOKBACK_MINUTES", "engine", "Look back for related designs (minutes)", "30", kind="int"),
]

SCHEMA_BY_KEY = {s.key: s for s in SCHEMA}

_lock = threading.RLock()
_cache: dict[str, str] = {}     # decrypted values saved in the app
_loaded = False
_fernet: Fernet | None = None


# ------------------------------------------------------------
#  Encryption
# ------------------------------------------------------------

def _get_fernet() -> Fernet:
    """Load the install's encryption key, creating it on first run.
    The key stays on this computer; without it the stored secrets are unreadable."""
    global _fernet
    if _fernet is None:
        os.makedirs(DATA_DIR, exist_ok=True)
        if not os.path.exists(KEY_PATH):
            with open(KEY_PATH, "wb") as f:
                f.write(Fernet.generate_key())
        with open(KEY_PATH, "rb") as f:
            _fernet = Fernet(f.read().strip())
    return _fernet


def _encrypt(value: str) -> str:
    return _get_fernet().encrypt(value.encode()).decode()


def _decrypt(token: str) -> str:
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        logger.error("A saved secret could not be decrypted (data/secret.key changed?). Re-enter it in Settings.")
        return ""


# ------------------------------------------------------------
#  Storage
# ------------------------------------------------------------

def _connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=30)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            is_secret INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
    """)
    return conn


def _load():
    """Read all saved settings into memory once."""
    global _loaded
    with _lock:
        if _loaded:
            return
        with _connect() as conn:
            rows = conn.execute("SELECT key, value, is_secret FROM settings").fetchall()
        _cache.clear()
        for key, value, is_secret in rows:
            _cache[key] = _decrypt(value) if is_secret else value
        _loaded = True


def init():
    """Create the settings table and copy any values from .env that
    aren't saved in the app yet, so existing installs carry over."""
    _load()
    imported = []
    for s in SCHEMA:
        env_value = os.environ.get(s.key, "").strip()
        if s.key not in _cache and env_value:
            set(s.key, env_value)
            imported.append(s.key)
    if imported:
        logger.info("Imported %d setting(s) from .env into the app", len(imported))


# ------------------------------------------------------------
#  Public API
# ------------------------------------------------------------

def get_raw(key: str) -> str:
    """The setting as text, following app → .env → default."""
    _load()
    with _lock:
        if key in _cache:
            return _cache[key]
    env_value = os.environ.get(key)
    if env_value is not None and env_value.strip():
        return env_value.strip()
    s = SCHEMA_BY_KEY.get(key)
    return s.default if s else ""


def get(key: str):
    """The setting converted to its type (int, list or str)."""
    raw = get_raw(key)
    s = SCHEMA_BY_KEY.get(key)
    kind = s.kind if s else "text"
    if kind == "int":
        try:
            return int(raw)
        except (TypeError, ValueError):
            return int(s.default) if s and s.default else 0
    if kind == "list":
        return [part.strip() for part in raw.split(",") if part.strip()]
    return raw


def set(key: str, value) -> None:
    """Save a setting in the app. Secrets are encrypted before storing."""
    if key not in SCHEMA_BY_KEY:
        raise KeyError(f"Unknown setting: {key}")
    s = SCHEMA_BY_KEY[key]
    if isinstance(value, (list, tuple)):
        value = ",".join(str(v).strip() for v in value)
    value = "" if value is None else str(value).strip()
    if s.kind == "int" and value:
        int(value)  # raises ValueError for bad input
    stored = _encrypt(value) if (s.secret and value) else value
    _load()
    with _lock:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO settings (key, value, is_secret, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "is_secret = excluded.is_secret, updated_at = excluded.updated_at",
                (key, stored, int(s.secret), datetime.now().isoformat(timespec="seconds")),
            )
        _cache[key] = value


def set_many(values: dict) -> None:
    for key, value in values.items():
        set(key, value)


def is_set(key: str) -> bool:
    return bool(get_raw(key))


def mask(value: str) -> str:
    if not value:
        return ""
    if len(value) < 10:
        return "••••"
    return value[:4] + "••••" + value[-4:]


def export_for_ui() -> list[dict]:
    """All settings for the Settings page. Secret values are masked."""
    out = []
    for s in SCHEMA:
        value = get_raw(s.key)
        out.append({
            "key": s.key,
            "group": s.group,
            "label": s.label,
            "help": s.help,
            "kind": s.kind,
            "secret": s.secret,
            "is_set": bool(value),
            "value": mask(value) if s.secret else value,
            "default": s.default,
        })
    return out


def missing_for_setup() -> list[str]:
    """What still has to be filled in before the engine can do its job."""
    missing = []
    if not is_set("BRAND_NAME"):
        missing.append("BRAND_NAME")
    if not any(is_set(k) for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")):
        missing.append("AI_KEY")
    return missing
