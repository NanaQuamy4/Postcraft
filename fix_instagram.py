# ============================================================
#  DESIGN AGENT — Instagram Setup Fixer
#  Run this once to find and fix your Instagram Business ID
#  Usage: python fix_instagram.py
# ============================================================

import os
import requests
from dotenv import load_dotenv
load_dotenv()

PAGE_TOKEN = os.getenv("FACEBOOK_PAGE_TOKEN", "")
PAGE_ID    = os.getenv("FACEBOOK_PAGE_ID", "")
APP_ID     = os.getenv("META_APP_ID", "")
APP_SECRET = os.getenv("META_APP_SECRET", "")

def save_instagram_id(ig_id):
    """Save Instagram ID to .env file."""
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    with open(env_path, "r", encoding="utf-8") as f:
        content = f.read()
    if "INSTAGRAM_BUSINESS_ID=" in content:
        lines = content.split("\n")
        for i, line in enumerate(lines):
            if line.startswith("INSTAGRAM_BUSINESS_ID="):
                lines[i] = f"INSTAGRAM_BUSINESS_ID={ig_id}"
        content = "\n".join(lines)
    else:
        content += f"\nINSTAGRAM_BUSINESS_ID={ig_id}"
    with open(env_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"✅ Saved INSTAGRAM_BUSINESS_ID={ig_id} to .env")


def try_method_1():
    """Standard instagram_business_account field."""
    print("\n🔍 Method 1: instagram_business_account...")
    r = requests.get(
        f"https://graph.facebook.com/v25.0/{PAGE_ID}",
        params={"fields": "instagram_business_account", "access_token": PAGE_TOKEN}
    )
    data = r.json()
    print(f"   Response: {data}")
    ig = data.get("instagram_business_account")
    if ig and ig.get("id"):
        return ig["id"]
    return None


def try_method_2():
    """connected_instagram_account field."""
    print("\n🔍 Method 2: connected_instagram_account...")
    r = requests.get(
        f"https://graph.facebook.com/v25.0/{PAGE_ID}",
        params={"fields": "connected_instagram_account", "access_token": PAGE_TOKEN}
    )
    data = r.json()
    print(f"   Response: {data}")
    ig = data.get("connected_instagram_account")
    if ig and ig.get("id"):
        return ig["id"]
    return None


def try_method_3():
    """Search via /me?fields=accounts."""
    print("\n🔍 Method 3: user accounts with instagram fields...")
    r = requests.get(
        "https://graph.facebook.com/v25.0/me/accounts",
        params={
            "fields":       "instagram_business_account,connected_instagram_account,name,id",
            "access_token": PAGE_TOKEN
        }
    )
    data = r.json()
    print(f"   Response: {data}")
    for page in data.get("data", []):
        ig = page.get("instagram_business_account") or page.get("connected_instagram_account")
        if ig and ig.get("id"):
            return ig["id"]
    return None


def try_method_4():
    """Use page token directly to query instagram accounts."""
    print("\n🔍 Method 4: Direct Instagram user lookup via page...")
    r = requests.get(
        f"https://graph.facebook.com/v25.0/{PAGE_ID}",
        params={
            "fields":       "name,instagram_accounts",
            "access_token": PAGE_TOKEN
        }
    )
    data = r.json()
    print(f"   Response: {data}")
    accounts = data.get("instagram_accounts", {}).get("data", [])
    if accounts:
        return accounts[0].get("id")
    return None


def check_token_permissions():
    """Check what permissions the current token has."""
    print("\n🔐 Checking token permissions...")
    r = requests.get(
        "https://graph.facebook.com/v25.0/me/permissions",
        params={"access_token": PAGE_TOKEN}
    )
    data = r.json()
    granted = [p["permission"] for p in data.get("data", []) if p.get("status") == "granted"]
    print(f"   Granted permissions: {granted}")
    return granted


def main():
    print("=" * 55)
    print("  Instagram Business ID Setup Fixer")
    print("=" * 55)

    if not PAGE_TOKEN:
        print("❌ No FACEBOOK_PAGE_TOKEN in .env — add it first")
        return

    # Check permissions first
    permissions = check_token_permissions()
    has_ig_permission = any("instagram" in p for p in permissions)

    if not has_ig_permission:
        print("\n⚠️  WARNING: No Instagram permissions found in token!")
        print("   The token needs instagram_content_publish permission.")
        print("\n   Fix: Go to Graph API Explorer, add instagram_content_publish")
        print("   permission, regenerate token, update FACEBOOK_PAGE_TOKEN in .env")

    # Try all methods
    ig_id = (
        try_method_1() or
        try_method_2() or
        try_method_3() or
        try_method_4()
    )

    if ig_id:
        print(f"\n✅ FOUND Instagram Business ID: {ig_id}")
        save_instagram_id(ig_id)
        print("\n🚀 Instagram is now configured! Run python main.py to start.")
    else:
        print("\n❌ Could not find Instagram Business ID automatically.")
        print("\nThe issue is one of these:")
        print("1. Token missing instagram permissions")
        print("2. Instagram not switched to Professional/Business account")
        print("3. Instagram not linked to WillStudios Facebook page")
        print("\nManual fix steps:")
        print("━" * 40)
        print("STEP 1: On Instagram app:")
        print("  Settings → Account type and tools")
        print("  → Switch to Professional Account → Business")
        print("  → Link to WillStudios Facebook page")
        print()
        print("STEP 2: Get token with Instagram permissions:")
        print("  → Go to: https://developers.facebook.com/tools/explorer/")
        print("  → Add permission: instagram_content_publish")
        print("  → Add permission: instagram_basic")
        print("  → Generate Access Token → select WillStudios")
        print("  → Update FACEBOOK_PAGE_TOKEN in .env")
        print()
        print("STEP 3: Run this script again:")
        print("  python fix_instagram.py")


if __name__ == "__main__":
    main()
