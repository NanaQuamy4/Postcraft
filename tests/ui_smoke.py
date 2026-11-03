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
    page.get_by_role("button", name="Skip for now").click()
    check("step 4 is done", lambda: expect(page.get_by_role("heading", name="You're set")).to_be_visible())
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
