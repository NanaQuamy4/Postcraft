# ============================================================
#  DESIGN AGENT — Security Module
#  Centralised security: input validation, sanitisation,
#  rate limiting, path traversal prevention, secrets mgmt
# ============================================================

import os
import re
import hmac
import hashlib
import logging
import time
import threading
from pathlib import Path
from functools import wraps

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
#  1. SECRETS — never hardcode, always from env
# ─────────────────────────────────────────────────────────────

class Secrets:
    """
    Credentials, read from the settings store (core/settings.py).
    Raises clearly if a required secret is missing. Never logged.
    """
    _cache: dict = {}
    _lock = threading.Lock()

    @classmethod
    def get(cls, key: str, required: bool = False) -> str:
        from core import settings
        value = settings.get_raw(key)
        if required and not value:
            raise EnvironmentError(
                f"Required secret '{key}' is not set. "
                f"Add it in Settings."
            )
        return value

    @classmethod
    def set(cls, key: str, value: str):
        """Update a secret's cached value immediately (e.g. after
        auto-discovering or refreshing a credential mid-run), so the
        rest of the running process sees the new value without needing
        a restart."""
        from core import settings
        settings.set(key, value)

    @classmethod
    def clear_cache(cls):
        """Clear cached secrets (e.g. after token refresh)."""
        with cls._lock:
            cls._cache.clear()

    @classmethod
    def mask(cls, value: str) -> str:
        """Return a masked version safe for logging."""
        if not value or len(value) < 8:
            return "***"
        return value[:4] + "***" + value[-4:]


# ─────────────────────────────────────────────────────────────
#  2. PATH TRAVERSAL PREVENTION
# ─────────────────────────────────────────────────────────────

# Allowed image extensions — lowercase
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# Max file size: 50 MB
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024


def allowed_image_dirs() -> list[str]:
    """Folders designs may come from: the Bucket, plus the watch folder if one is set."""
    from config import BUCKET_DIR
    from core import settings
    return [d for d in (BUCKET_DIR, settings.get("WATCH_FOLDER")) if d]


def validate_file_path(file_path: str, watch_folder: str | list[str]) -> tuple[bool, str]:
    """
    Validate that a file path:
    - Is inside an allowed folder (no path traversal)
    - Has an allowed extension
    - Is within the size limit
    - Does not contain null bytes or dangerous characters
    Returns (is_valid, reason)
    """
    try:
        # Reject null bytes
        if "\x00" in file_path:
            return False, "Null byte in path"

        # Resolve paths to absolute, canonical form
        resolved = Path(file_path).resolve()
        folders = [watch_folder] if isinstance(watch_folder, str) else watch_folder
        allowed = [Path(f).resolve() for f in folders if f]

        # Must be inside one of the allowed folders
        if not any(resolved.is_relative_to(folder) for folder in allowed):
            return False, f"Path outside allowed folders: {file_path}"

        # Must exist and be a file
        if not resolved.is_file():
            return False, f"Not a regular file: {file_path}"

        # Extension check
        ext = resolved.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            return False, f"Extension not allowed: {ext}"

        # Size check
        size = resolved.stat().st_size
        if size > MAX_FILE_SIZE_BYTES:
            return False, f"File too large: {size} bytes"

        if size == 0:
            return False, "Empty file"

        return True, "OK"

    except Exception as e:
        return False, f"Validation error: {e}"


def safe_filename(filename: str) -> str:
    """
    Strip dangerous characters from a filename.
    Keeps alphanumerics, spaces, hyphens, underscores, dots.
    """
    safe = re.sub(r"[^\w\s\-.]", "", filename)
    safe = safe.strip(". ")
    return safe[:200] or "unnamed"


# ─────────────────────────────────────────────────────────────
#  3. INPUT SANITISATION
# ─────────────────────────────────────────────────────────────

# Max lengths for text fields
MAX_CAPTION_LEN   = 2200   # Instagram caption limit
MAX_HASHTAG_LEN   = 500
MAX_TAG_LEN       = 100
MAX_FILENAME_LEN  = 255

# Characters allowed in captions (broad — Unicode friendly)
_DANGEROUS_PATTERNS = [
    re.compile(r"<script", re.IGNORECASE),
    re.compile(r"javascript:", re.IGNORECASE),
    re.compile(r"on\w+\s*=", re.IGNORECASE),      # onclick=, onerror=, etc.
    re.compile(r"data:text/html", re.IGNORECASE),
]


def sanitise_text(text: str, max_len: int = MAX_CAPTION_LEN) -> str:
    """
    Sanitise a text string:
    - Strip null bytes
    - Truncate to max length
    - Remove dangerous patterns (XSS-style injections)
    - Strip leading/trailing whitespace
    """
    if not isinstance(text, str):
        text = str(text) if text else ""

    # Strip null bytes
    text = text.replace("\x00", "")

    # Truncate
    text = text[:max_len]

    # Check for dangerous patterns
    for pattern in _DANGEROUS_PATTERNS:
        if pattern.search(text):
            logger.warning("Dangerous pattern stripped from text input")
            text = pattern.sub("", text)

    return text.strip()


def sanitise_caption(caption: str) -> str:
    return sanitise_text(caption, MAX_CAPTION_LEN)


def sanitise_hashtags(hashtags: str) -> str:
    """Ensure hashtags only contain safe characters."""
    clean = sanitise_text(hashtags, MAX_HASHTAG_LEN)
    # Only allow word chars, spaces, #
    clean = re.sub(r"[^\w\s#]", "", clean)
    return clean.strip()


def sanitise_json_output(data: dict) -> dict:
    """
    Recursively sanitise all string values in a dict
    (used for AI response data before storing to DB).
    """
    if not isinstance(data, dict):
        return data
    result = {}
    for key, value in data.items():
        if isinstance(value, str):
            result[key] = sanitise_text(value)
        elif isinstance(value, list):
            result[key] = [
                sanitise_text(v) if isinstance(v, str) else v
                for v in value
            ]
        elif isinstance(value, dict):
            result[key] = sanitise_json_output(value)
        else:
            result[key] = value
    return result


# ─────────────────────────────────────────────────────────────
#  4. RATE LIMITING
# ─────────────────────────────────────────────────────────────

class RateLimiter:
    """
    Simple in-memory rate limiter.
    Prevents API abuse and runaway loops.
    """
    def __init__(self, max_calls: int, period_seconds: float):
        self.max_calls = max_calls
        self.period    = period_seconds
        self._calls    = []
        self._lock     = threading.Lock()

    def is_allowed(self) -> bool:
        now = time.monotonic()
        with self._lock:
            # Remove calls older than the period
            self._calls = [t for t in self._calls if now - t < self.period]
            if len(self._calls) >= self.max_calls:
                return False
            self._calls.append(now)
            return True

    def wait_if_needed(self):
        """Block until a call is allowed."""
        while not self.is_allowed():
            time.sleep(0.5)


# One global limiter per service
_limiters = {
    "gemini":      RateLimiter(max_calls=14,  period_seconds=60),
    "groq":        RateLimiter(max_calls=28,  period_seconds=60),
    "openrouter":  RateLimiter(max_calls=18,  period_seconds=60),
    "meta_post":   RateLimiter(max_calls=10,  period_seconds=3600),   # 10 posts/hour
    "imgbb":       RateLimiter(max_calls=30,  period_seconds=60),
    "telegram":    RateLimiter(max_calls=25,  period_seconds=60),
}


def get_limiter(service: str) -> RateLimiter:
    return _limiters.get(service, RateLimiter(max_calls=30, period_seconds=60))


def rate_limited(service: str):
    """Decorator that applies rate limiting to a function."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            limiter = get_limiter(service)
            if not limiter.is_allowed():
                logger.warning("Rate limit hit for service: %s", service)
                raise RuntimeError(f"Rate limit exceeded for {service}. Try again shortly.")
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# ─────────────────────────────────────────────────────────────
#  5. TELEGRAM AUTHENTICATION
#    Verify that incoming Telegram updates are genuinely
#    from Telegram and from YOUR chat only.
# ─────────────────────────────────────────────────────────────

def verify_telegram_chat(update: dict, allowed_chat_id: int) -> bool:
    """
    Reject any Telegram update not from the authorised chat ID.
    Prevents strangers from controlling your bot.
    """
    try:
        msg_chat = (
            update.get("message", {}).get("chat", {}).get("id") or
            update.get("callback_query", {}).get("message", {}).get("chat", {}).get("id")
        )
        if msg_chat is None:
            return False
        return int(msg_chat) == int(allowed_chat_id)
    except Exception:
        return False


def verify_telegram_webhook(request_body: bytes, signature: str, bot_token: str) -> bool:
    """
    Verify Telegram webhook signature using HMAC-SHA256.
    Use this if you ever switch to webhook mode.
    """
    secret = hashlib.sha256(bot_token.encode()).digest()
    expected = hmac.new(secret, request_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.lstrip("sha256="))


# ─────────────────────────────────────────────────────────────
#  6. API RESPONSE VALIDATION
# ─────────────────────────────────────────────────────────────

def validate_meta_response(response_data: dict, context: str = "") -> tuple[bool, str]:
    """
    Check a Meta API response for errors.
    Returns (success, error_message).
    """
    if "error" in response_data:
        err = response_data["error"]
        code    = err.get("code", "?")
        message = err.get("message", "Unknown error")
        subcode = err.get("error_subcode", "")
        logger.error("Meta API error [%s] code=%s sub=%s: %s", context, code, subcode, message)
        return False, f"Meta API error {code}: {message}"

    if "id" in response_data:
        return True, ""

    return False, f"Unexpected Meta response: {response_data}"


def validate_ai_response(data: dict, required_fields: list) -> tuple[bool, str]:
    """
    Ensure an AI JSON response contains all required fields
    and that values are non-empty strings.
    """
    if not isinstance(data, dict):
        return False, "Response is not a dict"

    for field in required_fields:
        if field not in data:
            return False, f"Missing field: {field}"
        if isinstance(data[field], str) and not data[field].strip():
            return False, f"Empty field: {field}"

    return True, ""


# ─────────────────────────────────────────────────────────────
#  7. SECURE LOGGING
#    Ensure secrets never appear in logs.
# ─────────────────────────────────────────────────────────────

_SECRET_KEYS = [
    "FACEBOOK_PAGE_TOKEN", "META_APP_SECRET", "TELEGRAM_BOT_TOKEN",
    "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "IMGBB_API_KEY",
]

_SECRET_PATTERN = re.compile(
    r"(EAA[A-Za-z0-9]+|sk-[A-Za-z0-9]+|AIza[A-Za-z0-9\-_]+|"
    r"gsk_[A-Za-z0-9]+|sk-or-[A-Za-z0-9]+|[0-9]{10}:AA[A-Za-z0-9\-_]+)",
    re.MULTILINE
)


class SecureFormatter(logging.Formatter):
    """Log formatter that redacts secrets from log messages."""

    def format(self, record: logging.LogRecord) -> str:
        formatted = super().format(record)
        return _SECRET_PATTERN.sub("[REDACTED]", formatted)


def setup_secure_logging(log_path: str, level=logging.INFO):
    """
    Configure logging with:
    - Secret redaction in all handlers
    - File rotation to prevent unbounded log growth
    - Console output for INFO+
    """
    from logging.handlers import RotatingFileHandler
    import os

    os.makedirs(os.path.dirname(log_path), exist_ok=True)

    fmt = SecureFormatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    # Rotating file handler — max 5 MB, keep 3 backups
    fh = RotatingFileHandler(log_path, maxBytes=5*1024*1024, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)

    # Console handler
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    ch.setLevel(logging.WARNING)   # Only warnings+ to console to avoid leaking to screen
    root.addHandler(ch)

    return root


# ─────────────────────────────────────────────────────────────
#  8. FILE INTEGRITY CHECK
#    Detect if config files have been tampered with.
# ─────────────────────────────────────────────────────────────

def hash_file(path: str) -> str:
    """Return SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def check_env_file_permissions(env_path: str):
    """
    Warn if .env file has world-readable permissions.
    Windows uses a different permission model — check is skipped there.
    """
    import platform
    if platform.system() == "Windows":
        # Windows handles permissions via ACLs not Unix bits
        # Ensure .env is not in a publicly shared folder
        env_abs = os.path.abspath(env_path)
        if any(p in env_abs.lower() for p in ["public", "shared", "users\\public"]):
            logger.warning(
                "SECURITY WARNING: .env file may be in a public folder: %s", env_abs
            )
        return
    try:
        import stat
        mode = os.stat(env_path).st_mode
        if mode & stat.S_IROTH:
            logger.warning(
                "SECURITY WARNING: .env file is world-readable! Run: chmod 600 %s", env_path
            )
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────
#  9. STARTUP SECURITY CHECK
# ─────────────────────────────────────────────────────────────

def run_startup_checks(env_path: str, watch_folder: str):
    """
    Run all security checks at startup.
    Logs warnings for any issues found.
    """
    issues = []

    from core import settings

    # 1. .env is optional now; if one exists, make sure it isn't exposed
    if os.path.exists(env_path):
        check_env_file_permissions(env_path)

    # 2. Watch folder is optional (the Bucket replaces it)
    if watch_folder and not os.path.exists(watch_folder):
        issues.append(f"⚠️  Watch folder not found: {watch_folder}")

    # 3. Setup basics, then posting credentials
    for item in settings.missing_for_setup():
        label = "an AI key" if item == "AI_KEY" else settings.SCHEMA_BY_KEY[item].label
        issues.append(f"⚠️  Not set up yet: {label}")
    for key in ("FACEBOOK_PAGE_TOKEN", "FACEBOOK_PAGE_ID", "INSTAGRAM_BUSINESS_ID"):
        if not settings.is_set(key):
            issues.append(f"⚠️  Missing: {settings.SCHEMA_BY_KEY[key].label} (needed to post)")

    # 4. Check data directory is not world-writable (Unix only)
    import platform
    data_dir = os.path.join(os.path.dirname(env_path), "data")
    if os.path.exists(data_dir) and platform.system() != "Windows":
        try:
            import stat
            mode = os.stat(data_dir).st_mode
            if mode & stat.S_IWOTH:
                issues.append("⚠️  data/ directory is world-writable")
        except Exception:
            pass

    if issues:
        print("\n🔒 SECURITY CHECKS:")
        for issue in issues:
            print(f"   {issue}")
        print()
    else:
        print("🔒 Security checks passed.\n")

    return len([i for i in issues if i.startswith("❌")]) == 0
