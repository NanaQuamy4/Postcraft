# ============================================================
#  DESIGN AGENT — Configuration
#  Secrets live in .env (copy from .env.example)
# ============================================================

import os

from dotenv import load_dotenv

load_dotenv()

# ------------------------------------------------------------
# 1. YOUR DESIGN FOLDER
# ------------------------------------------------------------
WATCH_FOLDER = os.getenv("WATCH_FOLDER", r"C:\Users\Wlliams\Desktop\Wills")

SUPPORTED_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"]

# ------------------------------------------------------------
# 2. API KEYS (set in .env)
# ------------------------------------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# AI models — providers retire models often. When one stops working,
# change the name in .env instead of editing code.
# Groq list: https://console.groq.com/docs/models
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")      # must read images
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "openai/gpt-oss-120b")       # carousel captions
# Comma-separated, tried in order. "-latest" aliases follow Google's current models.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest,gemini-flash-latest")
GEMINI_MODELS = [m.strip() for m in GEMINI_MODEL.split(",") if m.strip()]
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash")

# ------------------------------------------------------------
# 3. YOUR BRAND INFO
# ------------------------------------------------------------
BRAND_NAME = os.getenv("BRAND_NAME", "willstudios_")
BRAND_NICHE = os.getenv("BRAND_NICHE", "Graphic Designer")
BRAND_LOCATION = os.getenv("BRAND_LOCATION", "Kumasi, Ghana")
BRAND_INSTAGRAM = os.getenv("BRAND_INSTAGRAM", "@willstudios_")
BRAND_TIKTOK = os.getenv("BRAND_TIKTOK", "@willstudios_")
BRAND_FACEBOOK = os.getenv("BRAND_FACEBOOK", "Your Facebook Page Name")
BRAND_TONE = os.getenv("BRAND_TONE", "creative, professional, engaging")
# Who the posts are written for. Default is worldwide so posts aren't limited to one country.
TARGET_AUDIENCE = os.getenv(
    "TARGET_AUDIENCE",
    "Global — the worldwide design community and potential clients in any country",
)

# ------------------------------------------------------------
# 4. DATABASE
# ------------------------------------------------------------
DATABASE_PATH = os.path.join(os.path.dirname(__file__), "data", "posted.db")

# ------------------------------------------------------------
# 5. LOGS
# ------------------------------------------------------------
LOG_PATH = os.path.join(os.path.dirname(__file__), "logs", "agent.log")

# ------------------------------------------------------------
# 6. PROJECT GROUPING (batch drops)
# ------------------------------------------------------------
# Wait this many seconds after the last file before processing a batch
PROJECT_BATCH_WINDOW_SECONDS = int(os.getenv("PROJECT_BATCH_WINDOW_SECONDS", "12"))
# Also check recent ungrouped designs within this window for related work
PROJECT_GROUPING_LOOKBACK_MINUTES = int(os.getenv("PROJECT_GROUPING_LOOKBACK_MINUTES", "30"))
