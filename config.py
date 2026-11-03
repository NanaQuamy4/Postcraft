# ============================================================
#  POSTCRAFT — Configuration
#  Only fixed paths live here. Everything a user can change
#  (brand, API keys, models, folders) is in core/settings.py
#  and is edited in the app, not in code.
# ============================================================

import os
import sys

from dotenv import load_dotenv

# Installed app (built with PyInstaller) or running from the source code?
FROZEN = getattr(sys, "frozen", False)

if FROZEN:
    # Program files can't be written to, so user data lives in the user's
    # profile, where it also survives updates and reinstalls
    APP_HOME = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Postcraft")
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    APP_HOME = BASE_DIR
# POSTCRAFT_HOME moves all of Postcraft's files (data and logs), e.g. for tests
APP_HOME = os.getenv("POSTCRAFT_HOME") or APP_HOME

# POSTCRAFT_DATA_DIR moves the database and key elsewhere (servers, tests)
DATA_DIR = os.getenv("POSTCRAFT_DATA_DIR") or os.path.join(APP_HOME, "data")
DATABASE_PATH = os.path.join(DATA_DIR, "posted.db")
# Designs uploaded through the Bucket
BUCKET_DIR = os.path.join(DATA_DIR, "bucket")
LOG_DIR = os.path.join(APP_HOME, "logs")
LOG_PATH = os.path.join(LOG_DIR, "agent.log")

SUPPORTED_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"]

# The installed app has no console window, so there's nowhere for output to go.
# Send it to a file instead (some libraries fail if there's no output at all).
if sys.stdout is None or sys.stderr is None:
    os.makedirs(LOG_DIR, exist_ok=True)
    _console = open(os.path.join(LOG_DIR, "console.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _console
    sys.stderr = sys.stderr or _console

# Status messages use emoji. When output isn't a console window (redirected,
# started from a shortcut or installer), Windows falls back to an encoding
# that can't print them and startup crashes. Every entry point imports this
# module first, so fix it once here.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# .env is optional: older installs and servers can still use it
if not FROZEN:
    load_dotenv(os.path.join(BASE_DIR, ".env"))


def __getattr__(name):
    """`from config import BRAND_NAME` still works: any setting name is
    looked up in the settings store at the moment it's read."""
    if name == "GEMINI_MODELS":
        name = "GEMINI_MODEL"
    from core import settings
    if name in settings.SCHEMA_BY_KEY:
        return settings.get(name)
    raise AttributeError(f"module 'config' has no attribute {name!r}")
