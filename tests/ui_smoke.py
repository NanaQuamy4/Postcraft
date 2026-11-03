"""
Click through the Postcraft interface as a brand-new user.

Starts its own server on port 8799 with an empty, temporary data folder,
so your real settings are never touched. Uses the Edge already installed
on Windows.

    pip install playwright
    python tests/ui_smoke.py
"""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright, expect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "http://127.0.0.1:8799"
SHOTS = os.path.join(tempfile.gettempdir(), "postcraft-ui-shots")
os.makedirs(SHOTS, exist_ok=True)
results = []

# Fresh install: empty data folder, and .env values hidden from the server
SERVER = """
import os, sys
sys.path.insert(0, os.getcwd())
import config
from core import settings
for s in settings.SCHEMA: os.environ.pop(s.key, None)
import uvicorn
from web.app import app
uvicorn.run(app, host="127.0.0.1", port=8799, log_level="warning")
"""
data_dir = tempfile.mkdtemp(prefix="postcraft-test-")
server = subprocess.Popen([sys.executable, "-W", "ignore", "-c", SERVER], cwd=ROOT,
                          env={**os.environ, "POSTCRAFT_DATA_DIR": data_dir})
for _ in range(50):
    try:
        urllib.request.urlopen(BASE + "/api/status", timeout=1)
        break
    except Exception:
        time.sleep(0.2)
import atexit  # noqa: E402
atexit.register(server.terminate)  # stop the server even if a step crashes


def check(name, fn):
    try:
        fn()
        results.append(("PASS", name))
    except Exception as e:
        results.append(("FAIL", f"{name}: {str(e).splitlines()[0][:200]}"))


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("console", lambda m: m.type in ("error", "warning") and "status of 422" not in m.text and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())

    page.goto(BASE + "/")
    check("first run opens the wizard", lambda: expect(page.get_by_role("heading", name="Your brand")).to_be_visible())
    check("address is #/setup", lambda: expect(page).to_have_url(BASE + "/#/setup"))

    page.get_by_role("button", name="Continue").click()
    check("empty brand name is blocked", lambda: expect(page.get_by_text("Add your brand name to continue")).to_be_visible())

    page.get_by_label("Brand name").fill("Test Studio")
    check("error clears when typing", lambda: expect(page.get_by_text("Add your brand name to continue")).to_have_count(0))
    page.get_by_label("Instagram handle").fill("@teststudio")
    page.get_by_role("button", name="Continue").click()
    check("step 2 is AI keys", lambda: expect(page.get_by_role("heading", name="AI keys")).to_be_visible())

    gemini_link = page.get_by_role("link", name="Get a free Gemini key")
    check("AI step links to where to get a key",
          lambda: expect(gemini_link).to_have_attribute("href", "https://aistudio.google.com/apikey"))
    check("key link opens in a new tab", lambda: expect(gemini_link).to_have_attribute("target", "_blank"))
    gemini_field = page.locator(".field", has=page.get_by_label("Google Gemini key"))
    gemini_field.get_by_text("How to get this").click()
    check("How to get this shows steps", lambda: expect(gemini_field.locator(".how-to li").nth(1)).to_contain_text("Create API key"))
    check("optional fields are marked", lambda: expect(page.locator(".field", has=page.get_by_label("Groq key")).locator(".optional")).to_be_visible())
    page.get_by_role("button", name="Continue").click()
    check("no AI key is blocked", lambda: expect(page.get_by_text("Add at least one AI key to continue")).to_be_visible())

    page.get_by_label("Groq key").fill("gsk_fake_key_for_testing_123")
    page.locator(".field", has=page.get_by_label("Groq key")).get_by_role("button", name="Test").click()
    check("Test reports a rejected key", lambda: expect(page.get_by_text("Groq rejected this key")).to_be_visible(timeout=20000))
    page.get_by_role("button", name="Continue").click()
    check("step 3 is Facebook", lambda: expect(page.get_by_role("heading", name="Connect Facebook & Instagram")).to_be_visible())
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-wiz3.png"))

    page.get_by_role("button", name="Back").click()
    check("Back returns to AI keys with key saved",
          lambda: expect(page.get_by_text("Saved (gsk_")).to_be_visible())
    page.get_by_role("button", name="Continue").click()
    check("Facebook step starts with the app ID", lambda: expect(page.locator(".field label").first).to_contain_text("Meta app ID"))
    check("token field links to Graph API Explorer", lambda: expect(page.get_by_role("link", name="Open Graph API Explorer")).to_be_visible())
    page.get_by_role("button", name="Skip for now").click()
    check("Telegram step is offered", lambda: expect(page.get_by_role("heading", name="Phone alerts (optional)")).to_be_visible())
    check("Telegram step links to BotFather", lambda: expect(page.get_by_role("link", name="Open BotFather in Telegram")).to_have_attribute("href", "https://t.me/BotFather"))
    page.get_by_role("button", name="Skip for now").click()
    check("last step is done", lambda: expect(page.get_by_role("heading", name="You're set")).to_be_visible())
    page.get_by_role("button", name="Open the Bucket").click()
    check("wizard ends on the Bucket", lambda: expect(page.get_by_role("heading", name="Bucket")).to_be_visible())
    page.get_by_role("link", name="Home").first.click()
    check("Home shows the brand", lambda: expect(page.get_by_role("heading", name="Test Studio")).to_be_visible())
    check("Home shows the handle", lambda: expect(page.get_by_text("Graphic Designer · @teststudio")).to_be_visible())
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-home.png"))

    page.get_by_role("link", name="Settings").first.click()
    check("Settings page opens", lambda: expect(page.get_by_role("heading", name="Settings")).to_be_visible())
    page.get_by_role("link", name="Brand profile").click()
    page.get_by_label("Tone of voice").fill("bold, playful")
    page.get_by_role("button", name="Save changes").click()
    check("Saving shows a toast", lambda: expect(page.get_by_role("status")).to_have_text("Saved"))
    page.get_by_role("button", name="Save changes").click()
    check("Saving again with no edits says so", lambda: expect(page.get_by_role("status")).to_have_text("No changes to save"))

    page.goto(BASE + "/#/settings/engine")
    page.get_by_label("Group designs dropped within (seconds)").fill("")
    page.get_by_label("Also watch a folder on this computer").fill("C:/no/such/folder")
    page.get_by_role("button", name="Save changes").click()
    check("Bad folder shows a field error", lambda: expect(page.get_by_text("This folder doesn't exist on this computer")).to_be_visible())

    page.goto(BASE + "/#/settings")
    page.get_by_role("switch", name="Dark mode").click()
    check("Theme switches to light", lambda: expect(page.locator("html")).to_have_attribute("data-theme", "light"))
    page.reload()
    check("Theme is remembered after reload", lambda: expect(page.locator("html")).to_have_attribute("data-theme", "light"))
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-settings-light.png"))
    page.get_by_role("switch", name="Dark mode").click()

    # ---- Bucket (real engine; the fake AI key makes analysis fail, which is what we check) ----
    page.goto(BASE + "/#/settings/engine")
    page.get_by_label("Group designs dropped within (seconds)").fill("1")
    page.get_by_label("Also watch a folder on this computer").fill("")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_role("status")).to_have_text("Saved")

    from PIL import Image
    img_dir = tempfile.mkdtemp(prefix="postcraft-imgs-")
    images = []
    for name, color in (("Flyer one.png", "red"), ("Flyer two.jpg", "navy")):
        path = os.path.join(img_dir, name)
        Image.new("RGB", (800, 1000), color).save(path)
        images.append(path)
    notes = os.path.join(img_dir, "notes.txt")
    with open(notes, "w") as f:
        f.write("not an image")

    page.goto(BASE + "/#/bucket")
    check("Bucket page opens", lambda: expect(page.get_by_role("heading", name="Bucket")).to_be_visible())
    upload = page.locator("input[type=file]")
    upload.set_input_files(images + [notes])
    check("upload summary", lambda: expect(page.get_by_role("status")).to_have_text("2 added · 1 couldn't be added"))
    check("Not added list explains why", lambda: expect(page.get_by_text("Not JPG, PNG or WEBP")).to_be_visible())
    check("two tiles appear", lambda: expect(page.locator(".tile")).to_have_count(2))
    check("tiles show progress", lambda: expect(page.locator(".tile .chip.busy").first).to_be_visible())
    check("thumbnails load", lambda: page.wait_for_function(
        "[...document.querySelectorAll('.tile img')].every(i => i.complete && i.naturalWidth > 0)", timeout=10000))
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-bucket-busy.png"))
    check("failed analysis is shown", lambda: expect(page.get_by_text("Couldn't read")).to_have_count(2, timeout=90000))
    page.screenshot(path=os.path.join(SHOTS, "r-bucket-failed.png"))
    page.locator(".tile").first.get_by_role("button", name="Retry").click()
    check("Retry queues it again", lambda: expect(page.locator(".tile .chip.busy")).to_have_count(1))
    expect(page.get_by_text("Couldn't read")).to_have_count(2, timeout=90000)
    page.get_by_role("tab", name="Problems").click()
    check("Problems filter", lambda: expect(page.locator(".tile")).to_have_count(2))
    page.locator(".tile").first.get_by_role("button", name="Remove").click()
    check("Remove deletes it", lambda: expect(page.locator(".tile")).to_have_count(1))
    upload.set_input_files(images)
    check("duplicates are recognised", lambda: expect(page.get_by_role("status")).to_have_text("1 added · 1 already in Postcraft"))

    # ---- Review & Calendar (one seeded project; this server never runs the scheduler) ----
    import sqlite3
    from datetime import datetime, timedelta
    seed_dir = os.path.join(data_dir, "bucket", "seed")
    os.makedirs(seed_dir, exist_ok=True)
    with sqlite3.connect(os.path.join(data_dir, "posted.db")) as db:
        pid = db.execute("INSERT INTO projects (name, project_type, created_at, status, caption_instagram, "
                         "hashtags_instagram, hook_instagram, caption_tiktok, caption_facebook) "
                         "VALUES ('Kente Night 2026', 'event', ?, 'ready', 'Original caption', '#flyer', "
                         "'Hook line', 'TikTok caption', 'Facebook caption')", (datetime.now().isoformat(),)).lastrowid
        for i, color in enumerate(("purple", "orange")):
            path = os.path.join(seed_dir, f"slide{i + 1}.png")
            Image.new("RGB", (800, 1000), color).save(path)
            db.execute("INSERT INTO designs (file_path, file_hash, file_name, detected_at, status, ai_analysis, "
                       "project_id, sort_order, order_label) VALUES (?, ?, ?, ?, 'ready', 'ok', ?, ?, ?)",
                       (path, f"seed{i}", f"slide{i + 1}.png", datetime.now().isoformat(), pid, str(i),
                        "Main flyer" if i == 0 else "Details"))

    page.goto(BASE + "/#/review")
    page.reload()
    check("menu shows how many need review", lambda: expect(page.locator(".sidebar .badge")).to_have_text("1"))
    check("project is listed", lambda: expect(page.get_by_role("link", name="Kente Night 2026")).to_be_visible())
    page.get_by_role("link", name="Kente Night 2026").click()
    check("detail page opens", lambda: expect(page.get_by_role("heading", name="Kente Night 2026")).to_be_visible())
    check("slide 1 shows", lambda: expect(page.get_by_text("Slide 1 of 2 · Main flyer")).to_be_visible())
    page.get_by_role("button", name="Next slide").click()
    check("next slide", lambda: expect(page.get_by_text("Slide 2 of 2 · Details")).to_be_visible())
    check("can't schedule without Facebook",
          lambda: expect(page.get_by_role("button", name="Approve & schedule")).to_be_disabled())
    page.get_by_label("Caption").fill("Edited caption for the test")
    check("caption counter updates", lambda: expect(page.get_by_text("27 / 2,200")).to_be_visible())
    page.get_by_role("button", name="Save changes").first.click()
    check("edits save", lambda: expect(page.get_by_role("status")).to_have_text("Changes saved"))
    page.get_by_role("tab", name="TikTok").click()
    check("TikTok caption shows", lambda: expect(page.get_by_label("Caption")).to_have_value("TikTok caption"))
    page.reload()
    check("edit is still there after reload", lambda: expect(page.get_by_label("Caption")).to_have_value("Edited caption for the test"))

    r = page.request.put(BASE + "/api/settings", data={"values": {"FACEBOOK_PAGE_ID": "123", "FACEBOOK_PAGE_TOKEN": "fake-token"}})
    check("Facebook details saved for the test", lambda: r.ok or (_ for _ in ()).throw(AssertionError(r.status)))
    page.reload()
    tomorrow = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=30)
    page.get_by_role("button", name="Change", exact=True).click()
    page.get_by_label("Post at").fill(tomorrow.strftime("%Y-%m-%dT%H:%M"))
    page.get_by_role("button", name="Approve & schedule").click()
    check("approving schedules it", lambda: expect(page.get_by_role("status")).to_have_text("Scheduled"))
    check("status chip says Scheduled", lambda: expect(page.locator(".page-head .chip")).to_have_text("Scheduled"))
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-review-detail.png"))

    page.get_by_role("link", name="Calendar").first.click()
    if tomorrow.weekday() == 0:  # tomorrow is next week
        page.get_by_role("button", name="Next week").click()
    check("calendar shows it on the right day", lambda: expect(
        page.locator(".day", has=page.get_by_text("Kente Night 2026")).locator(".day-h b")).to_have_text(str(tomorrow.day)))
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-calendar.png"))
    page.locator(".post", has_text="Kente Night 2026").click()
    page.get_by_role("button", name="Unschedule").click()
    check("unschedule returns it to review", lambda: expect(page.locator(".page-head .chip")).to_have_text("Needs review"))
    page.get_by_role("button", name="Reject").click()
    check("reject", lambda: expect(page.locator(".page-head .chip")).to_have_text("Rejected"))
    page.get_by_role("button", name="Restore to review").click()
    check("restore", lambda: expect(page.locator(".page-head .chip")).to_have_text("Needs review"))
    page.get_by_role("link", name="Home").first.click()
    check("Home activity lists it", lambda: expect(page.locator(".feed").get_by_text("Kente Night 2026").first).to_be_visible())
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-home-activity.png"))

    page.goto(BASE + "/#/settings/ai")
    page.get_by_role("button", name="Remove").click()
    check("Removing the only AI key sends you back to setup",
          lambda: expect(page.get_by_role("heading", name="Your brand")).to_be_visible())

    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(BASE + "/#/settings")
    page.wait_for_timeout(400)
    page.screenshot(path=os.path.join(SHOTS, "r-mobile.png"))

    check("no console errors", lambda: (_ for _ in ()).throw(AssertionError("; ".join(errors))) if errors else None)
    browser.close()

server.terminate()

for status, name in results:
    print(status, name)
print("Screenshots:", SHOTS)
sys.exit(any(s == "FAIL" for s, _ in results))
