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
    help: str = ""          # one line under the field: what it's for
    link: str = ""          # where to get it (shown as a button)
    link_label: str = ""
    steps: tuple = ()       # "How to get this", shown as numbered steps
    optional: bool = False


# Permissions Postcraft needs on the Facebook token: posting, reading results
META_PERMISSIONS = ("pages_show_list, pages_read_engagement, pages_manage_posts, pages_read_user_content, "
                    "read_insights, instagram_basic, instagram_content_publish, instagram_manage_insights, "
                    "business_management")


# ------------------------------------------------------------
#  SCHEMA — the single list of settings. The setup wizard and
#  Settings page are built from this, so adding a setting here
#  is enough for it to appear in the app.
# ------------------------------------------------------------
SCHEMA = [
    # Brand
    Setting("BRAND_NAME", "brand", "Brand name",
            help="The name you post under, as people know you. e.g. willstudios_"),
    Setting("BRAND_NICHE", "brand", "What you do", "Graphic Designer",
            help="Shapes how captions describe your work. e.g. Graphic Designer, Brand Designer, Illustrator"),
    Setting("BRAND_LOCATION", "brand", "Home base", optional=True,
            help="City and country, e.g. Kumasi, Ghana. Only used when a flyer is about that place"),
    Setting("BRAND_INSTAGRAM", "brand", "Instagram handle", optional=True, help="e.g. @yourhandle"),
    Setting("BRAND_TIKTOK", "brand", "TikTok handle", optional=True, help="e.g. @yourhandle"),
    Setting("BRAND_FACEBOOK", "brand", "Facebook Page name", optional=True),
    Setting("BRAND_TONE", "brand", "Tone of voice", "creative, professional, engaging",
            help="A few words for how your captions should sound. e.g. bold, playful, warm"),
    Setting("TARGET_AUDIENCE", "brand", "Who your posts should reach",
            "Global — the worldwide design community and potential clients in any country",
            help='Leave as Global for worldwide reach, or narrow it, e.g. "Small businesses in the UK"'),

    # AI providers
    Setting("GEMINI_API_KEY", "ai", "Google Gemini key", secret=True,
            help="Free. Reads your designs and writes captions. Recommended as your first key",
            link="https://aistudio.google.com/apikey", link_label="Get a free Gemini key",
            steps=("Open Google AI Studio with the button above and sign in with your Google account.",
                   "Click Create API key. If asked, pick or create a project; any name is fine.",
                   "Copy the key and paste it here.",
                   "Click Test to check it works.")),
    Setting("GROQ_API_KEY", "ai", "Groq key", secret=True, optional=True,
            help="Free backup. If one AI service is busy, Postcraft tries the next",
            link="https://console.groq.com/keys", link_label="Get a free Groq key",
            steps=("Open the Groq console with the button above and sign up or sign in.",
                   "Click Create API Key and name it Postcraft.",
                   "Copy the key straight away (it starts with gsk_). Groq only shows it once.",
                   "Paste it here and click Test.")),
    Setting("OPENROUTER_API_KEY", "ai", "OpenRouter key", secret=True, optional=True,
            help="Optional second backup. Most models on OpenRouter need a few dollars of credit",
            link="https://openrouter.ai/settings/keys", link_label="Get an OpenRouter key",
            steps=("Open OpenRouter with the button above and sign in.",
                   "Click Create Key, name it Postcraft, and copy the key (it starts with sk-or-).",
                   "Paste it here and click Test.")),
    Setting("GEMINI_MODEL", "ai", "Gemini models", "gemini-flash-lite-latest,gemini-flash-latest",
            kind="list", help="Tried in order until one answers. Only change this if Test says a model is gone",
            link="https://ai.google.dev/gemini-api/docs/models", link_label="See Gemini models"),
    Setting("GROQ_VISION_MODEL", "ai", "Groq vision model", "qwen/qwen3.8-27b",
            help="Must be a model that can read images",
            link="https://console.groq.com/docs/models", link_label="See Groq models"),
    Setting("GROQ_TEXT_MODEL", "ai", "Groq text model", "openai/gpt-oss-120b",
            link="https://console.groq.com/docs/models", link_label="See Groq models"),
    Setting("OPENROUTER_MODEL", "ai", "OpenRouter model", "google/gemini-2.5-flash",
            link="https://openrouter.ai/models", link_label="See OpenRouter models"),

    # Posting (Meta)
    Setting("META_APP_ID", "meta", "Meta app ID",
            help="Your Meta developer app. Lets Postcraft keep your Facebook connection from expiring",
            link="https://developers.facebook.com/apps", link_label="Open your Meta apps",
            steps=("Open Meta for Developers with the button above and sign in with the Facebook account that runs your Page.",
                   "Click Create app. Choose Other, then Business, and give it any name, e.g. Postcraft for your brand.",
                   "In the app, add the products Facebook Login for Business and Instagram.",
                   "Go to App settings → Basic and copy the App ID here.")),
    Setting("META_APP_SECRET", "meta", "Meta app secret", secret=True,
            help="On the same page as the app ID",
            link="https://developers.facebook.com/apps", link_label="Open your Meta apps",
            steps=("In your app, go to App settings → Basic.",
                   "Next to App secret, click Show, confirm your password, and copy it here.",
                   "Keep it private: anyone with it can act as your app.")),
    Setting("FACEBOOK_PAGE_TOKEN", "meta", "Facebook token", secret=True,
            help="Lets Postcraft post to your Page and Instagram and read their results. "
                 "Paste the token you generate; Postcraft turns it into a Page token that doesn't expire",
            link="https://developers.facebook.com/tools/explorer", link_label="Open Graph API Explorer",
            steps=("Before you start: your Instagram must be a professional account (Instagram → Settings → "
                   "Account type and tools → Switch to professional account) and be linked to your Facebook Page "
                   "(Page settings → Linked accounts → Instagram).",
                   "Open Graph API Explorer with the button above. Under Meta App, choose your app.",
                   "Under User or Page, choose User token.",
                   f"Under Permissions, add all of these: {META_PERMISSIONS}.",
                   "Click Generate Access Token and allow everything in the Facebook window, including your Page "
                   "and Instagram account.",
                   "Copy the token and paste it here. Save the app ID and secret first, so Postcraft can make it "
                   "permanent.",
                   "Click Test. It should name your Page.")),
    Setting("FACEBOOK_PAGE_ID", "meta", "Facebook Page ID", optional=True,
            help="Leave blank if you manage one Page: Postcraft finds it from your token",
            steps=("Only needed if you manage more than one Page.",
                   "Open your Page on Facebook, then About → Page transparency. The Page ID is listed there.")),
    Setting("INSTAGRAM_BUSINESS_ID", "meta", "Instagram Business ID", optional=True,
            help="Found automatically from your Facebook Page. Leave blank"),
    Setting("IMGBB_API_KEY", "meta", "ImgBB key", secret=True,
            help="Free. Instagram can only post images from a web link, so Postcraft hosts them on ImgBB",
            link="https://api.imgbb.com/", link_label="Get a free ImgBB key",
            steps=("Open ImgBB with the button above and sign up or sign in.",
                   "Click Get API key, then copy the key and paste it here.")),

    # Telegram (optional alerts)
    Setting("TELEGRAM_BOT_TOKEN", "telegram", "Telegram bot token", secret=True, optional=True,
            help="Optional. Phone alerts with Approve and Reject buttons for when you're away from your computer",
            link="https://t.me/BotFather", link_label="Open BotFather in Telegram",
            steps=("Open BotFather in Telegram with the button above. It's Telegram's official bot for making bots.",
                   "Send /newbot, then give your bot a name and a username ending in bot, e.g. yourbrand_postcraft_bot.",
                   "BotFather replies with a token that looks like 123456789:ABC…. Copy it, paste it here, and save.",
                   "Open your new bot in Telegram and send /start. Postcraft links to your chat automatically.")),
    Setting("TELEGRAM_CHAT_ID", "telegram", "Telegram chat ID", optional=True,
            help="Filled in automatically when you send /start to your bot. Leave blank"),

    # Engine
    Setting("WATCH_FOLDER", "engine", "Also watch a folder on this computer", optional=True,
            help="Optional. Designs saved into this folder are picked up like Bucket uploads. "
                 "Paste the full path, e.g. C:\\Users\\you\\Desktop\\Designs"),
    Setting("PROJECT_BATCH_WINDOW_SECONDS", "engine", "Group designs dropped within (seconds)", "12", kind="int",
            help="Designs added this close together are checked to see if they belong to one carousel"),
    Setting("PROJECT_GROUPING_LOOKBACK_MINUTES", "engine", "Look back for related designs (minutes)", "30", kind="int",
            help="A design added later can still join a project from this far back"),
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
            "link": s.link,
            "link_label": s.link_label,
            "steps": list(s.steps),
            "optional": s.optional,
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
