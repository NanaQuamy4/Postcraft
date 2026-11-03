# ============================================================
#  POSTCRAFT — Configuration
#  Only fixed paths live here. Everything a user can change
#  (brand, API keys, models, folders) is in core/settings.py
#  and is edited in the app, not in code.
# ============================================================

import os

from dotenv import load_dotenv

# .env is optional: older installs and servers can still use it
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# POSTCRAFT_DATA_DIR moves the database and key elsewhere (servers, tests)
DATA_DIR = os.getenv("POSTCRAFT_DATA_DIR") or os.path.join(BASE_DIR, "data")
DATABASE_PATH = os.path.join(DATA_DIR, "posted.db")
# Designs uploaded through the Bucket
BUCKET_DIR = os.path.join(DATA_DIR, "bucket")
LOG_PATH = os.path.join(BASE_DIR, "logs", "agent.log")

SUPPORTED_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"]


def __getattr__(name):
    """`from config import BRAND_NAME` still works: any setting name is
    looked up in the settings store at the moment it's read."""
    if name == "GEMINI_MODELS":
        name = "GEMINI_MODEL"
    from core import settings
    if name in settings.SCHEMA_BY_KEY:
        return settings.get(name)
    raise AttributeError(f"module 'config' has no attribute {name!r}")
