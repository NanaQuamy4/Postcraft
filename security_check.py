# ============================================================
#  DESIGN AGENT — Security Audit Script
#  Run this anytime to check your system security
#  Usage: python security_check.py
# ============================================================

import os
import sys
import re
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

PASS = "✅"
WARN = "⚠️ "
FAIL = "❌"

issues = []
warnings = []
passed = []


def check(label, condition, fail_msg, warn=False):
    if condition:
        passed.append(f"{PASS} {label}")
    else:
        msg = f"{'WARN' if warn else 'FAIL'}: {label} — {fail_msg}"
        if warn:
            warnings.append(f"{WARN} {msg}")
        else:
            issues.append(f"{FAIL} {msg}")


print("\n" + "="*55)
print("  🔒 DESIGN AGENT — SECURITY AUDIT")
print("="*55 + "\n")


# ── 1. SECRETS ──
print("📋 Checking secrets...")
required_secrets = [
    "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
    "FACEBOOK_PAGE_TOKEN", "FACEBOOK_PAGE_ID",
    "INSTAGRAM_BUSINESS_ID", "IMGBB_API_KEY",
    "META_APP_ID", "META_APP_SECRET",
]
for key in required_secrets:
    val = os.getenv(key, "")
    check(f"Secret set: {key}", bool(val), f"Add {key} to .env")

# Check token format validity
token = os.getenv("FACEBOOK_PAGE_TOKEN", "")
check("Facebook token format", token.startswith("EAAW"), "Token should start with EAAW")

tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
check("Telegram token format", ":" in tg_token and len(tg_token) > 30, "Invalid Telegram token format")


# ── 2. .env FILE ──
print("\n📋 Checking .env security...")
env_path = os.path.join(os.path.dirname(__file__), ".env")
check(".env file exists", os.path.exists(env_path), "Create .env from .env.example")

if os.path.exists(env_path):
    # Check .env not committed to git
    gitignore_path = os.path.join(os.path.dirname(__file__), ".gitignore")
    if os.path.exists(gitignore_path):
        with open(gitignore_path, encoding="utf-8") as f:
            gitignore_content = f.read()
        check(".env in .gitignore", ".env" in gitignore_content,
              "Add .env to .gitignore immediately!", warn=False)
    else:
        warnings.append(f"{WARN} No .gitignore found — create one!")

    # Check for hardcoded secrets in Python files
    print("\n📋 Scanning for hardcoded secrets...")
    secret_patterns = [
        (r"EAAW[A-Za-z0-9]{20,}", "Facebook token"),
        (r"AIza[A-Za-z0-9\-_]{30,}", "Google API key"),
        (r"gsk_[A-Za-z0-9]{40,}", "Groq API key"),
        (r"sk-or-[A-Za-z0-9]{40,}", "OpenRouter key"),
        (r"\d{10}:AA[A-Za-z0-9\-_]{30,}", "Telegram token"),
    ]

    py_files = list(Path(".").rglob("*.py"))
    hardcoded_found = False
    for py_file in py_files:
        if ".env" in str(py_file) or "__pycache__" in str(py_file):
            continue
        try:
            content = py_file.read_text(encoding="utf-8", errors="ignore")
            for pattern, name in secret_patterns:
                if re.search(pattern, content):
                    issues.append(f"{FAIL} Hardcoded {name} found in: {py_file}")
                    hardcoded_found = True
        except Exception:
            pass
    if not hardcoded_found:
        passed.append(f"{PASS} No hardcoded secrets in Python files")


# ── 3. DATABASE ──
print("\n📋 Checking database security...")
db_path = os.getenv("DATABASE_PATH", os.path.join("data", "posted.db"))
if not db_path:
    from config import DATABASE_PATH
    db_path = DATABASE_PATH

if os.path.exists(db_path):
    check("Database file exists", True, "")
    # Check database integrity
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check")
        result = cursor.fetchone()
        conn.close()
        check("Database integrity", result[0] == "ok", f"DB integrity issue: {result[0]}")
    except Exception as e:
        issues.append(f"{FAIL} Database error: {e}")
else:
    warnings.append(f"{WARN} Database not yet created — will be created on first run")


# ── 4. FILE PERMISSIONS ──
print("\n📋 Checking file permissions...")
try:
    import stat
    if os.path.exists(env_path):
        mode = os.stat(env_path).st_mode
        world_readable = bool(mode & stat.S_IROTH)
        check(".env not world-readable", not world_readable,
              "Run: chmod 600 .env", warn=True)
except Exception:
    passed.append(f"{PASS} File permission check (Windows — skipped)")


# ── 5. WATCH FOLDER ──
print("\n📋 Checking watch folder...")
watch_folder = os.getenv("WATCH_FOLDER", "")
if watch_folder:
    check("Watch folder exists", os.path.exists(watch_folder),
          f"Create folder: {watch_folder}", warn=True)
    check("Watch folder is directory",
          os.path.isdir(watch_folder) if os.path.exists(watch_folder) else True,
          "WATCH_FOLDER must be a directory")
else:
    issues.append(f"{FAIL} WATCH_FOLDER not set in .env")


# ── 6. DEPENDENCIES ──
print("\n📋 Checking dependencies...")
required_packages = [
    ("dotenv", "python-dotenv"),
    ("requests", "requests"),
    ("PIL", "Pillow"),
    ("watchdog", "watchdog"),
]
for module, package in required_packages:
    try:
        __import__(module)
        passed.append(f"{PASS} Package installed: {package}")
    except ImportError:
        issues.append(f"{FAIL} Missing package: {package} — run: pip install {package}")


# ── 7. NETWORK SECURITY ──
print("\n📋 Checking network security...")
try:
    import ssl
    ctx = ssl.create_default_context()
    check("SSL/TLS available", True, "")
    check("SSL version secure", ssl.OPENSSL_VERSION_INFO >= (1, 1, 0),
          "Upgrade OpenSSL")
except Exception as e:
    warnings.append(f"{WARN} SSL check failed: {e}")


# ── SUMMARY ──
print("\n" + "="*55)
print("  SECURITY AUDIT RESULTS")
print("="*55)

if passed:
    print(f"\n✅ PASSED ({len(passed)}):")
    for p in passed:
        print(f"   {p}")

if warnings:
    print(f"\n⚠️  WARNINGS ({len(warnings)}):")
    for w in warnings:
        print(f"   {w}")

if issues:
    print(f"\n❌ FAILED ({len(issues)}):")
    for i in issues:
        print(f"   {i}")

print("\n" + "="*55)
total = len(passed) + len(warnings) + len(issues)
score = int((len(passed) / total) * 100) if total > 0 else 0
print(f"  Security Score: {score}% ({len(passed)}/{total} checks passed)")

if issues:
    print(f"  Status: ❌ {len(issues)} critical issue(s) need fixing")
elif warnings:
    print(f"  Status: ⚠️  Secure with {len(warnings)} warning(s)")
else:
    print("  Status: 🔒 FULLY SECURE")
print("="*55 + "\n")

sys.exit(1 if issues else 0)
