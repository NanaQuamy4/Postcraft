# ============================================================
#  POSTCRAFT — Web App
#  Serves the interface and the API it talks to.
#  Listens on this computer only (127.0.0.1).
# ============================================================

import os

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core import settings
from web.checks import TESTS, run_test

# Built interface (frontend/ → npm run build → web/dist)
DIST_DIR = os.path.join(os.path.dirname(__file__), "dist")
VERSION = "0.2.0"

app = FastAPI(title="Postcraft", docs_url=None, redoc_url=None, openapi_url=None)

_ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


@app.middleware("http")
async def local_only(request: Request, call_next):
    """Only answer this computer's own browser.
    - Host check blocks DNS-rebinding (a website pointing its domain at 127.0.0.1).
    - Origin check blocks other websites from sending changes to the app."""
    host = (request.headers.get("host") or "").rsplit(":", 1)[0]
    if host not in _ALLOWED_HOSTS:
        return JSONResponse({"detail": "Forbidden"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin:
            origin_host = origin.split("://", 1)[-1].rsplit(":", 1)[0]
            if origin_host not in _ALLOWED_HOSTS:
                return JSONResponse({"detail": "Forbidden"}, status_code=403)
        if not (request.headers.get("content-type") or "").startswith("application/json"):
            return JSONResponse({"detail": "Expected JSON"}, status_code=415)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


# ------------------------------------------------------------
#  API
# ------------------------------------------------------------

@app.get("/api/status")
def status():
    folder = settings.get("WATCH_FOLDER")
    return {
        "version": VERSION,
        "needs_setup": settings.missing_for_setup(),
        "brand": {k.lower(): settings.get(k) for k in (
            "BRAND_NAME", "BRAND_NICHE", "BRAND_LOCATION", "BRAND_INSTAGRAM", "TARGET_AUDIENCE")},
        "connections": {
            "gemini": settings.is_set("GEMINI_API_KEY"),
            "groq": settings.is_set("GROQ_API_KEY"),
            "openrouter": settings.is_set("OPENROUTER_API_KEY"),
            "facebook": settings.is_set("FACEBOOK_PAGE_TOKEN") and settings.is_set("FACEBOOK_PAGE_ID"),
            "instagram": settings.is_set("INSTAGRAM_BUSINESS_ID"),
            "telegram": settings.is_set("TELEGRAM_BOT_TOKEN"),
        },
        "watch_folder": {"path": folder, "exists": bool(folder) and os.path.isdir(folder)},
    }


@app.get("/api/settings")
def get_settings():
    return {"settings": settings.export_for_ui(), "testable": sorted(TESTS)}


class SettingsUpdate(BaseModel):
    values: dict[str, str | int | None] = {}
    clear: list[str] = []


@app.put("/api/settings")
def update_settings(body: SettingsUpdate):
    errors = {}
    to_save = {}
    for key, value in body.values.items():
        s = settings.SCHEMA_BY_KEY.get(key)
        if not s:
            errors[key] = "Unknown setting"
            continue
        value = "" if value is None else str(value).strip()
        if s.secret and not value:
            continue  # blank secret field = keep the saved one
        if s.kind == "int" and value:
            try:
                if int(value) < 0:
                    raise ValueError
            except ValueError:
                errors[key] = "Must be a whole number"
                continue
        if key == "WATCH_FOLDER" and value and not os.path.isdir(value):
            errors[key] = "This folder doesn't exist on this computer"
            continue
        to_save[key] = value
    for key in body.clear:
        if key not in settings.SCHEMA_BY_KEY:
            errors[key] = "Unknown setting"
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})

    settings.set_many(to_save)
    for key in body.clear:
        settings.set(key, "")

    # People usually paste their personal Facebook token; posting needs the Page's own
    notices = []
    if to_save.get("FACEBOOK_PAGE_TOKEN") or ("FACEBOOK_PAGE_ID" in to_save and settings.is_set("FACEBOOK_PAGE_TOKEN")):
        from core.meta_poster import to_page_token
        _, message = to_page_token(settings.get("FACEBOOK_PAGE_TOKEN"))
        if message != "Already a Page token.":
            notices.append(message)

    return {"saved": sorted(to_save) + sorted(body.clear), "needs_setup": settings.missing_for_setup(),
            "notices": notices}


class TestRequest(BaseModel):
    value: str | None = None


@app.post("/api/test/{key}")
def test_key(key: str, body: TestRequest):
    if key not in TESTS:
        raise HTTPException(status_code=404, detail="No test for this setting")
    return run_test(key, body.value)


# ------------------------------------------------------------
#  Interface
# ------------------------------------------------------------

if os.path.isdir(os.path.join(DIST_DIR, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST_DIR, "assets")), name="assets")
app.mount("/brand", StaticFiles(directory=os.path.join(DIST_DIR, "brand"), check_dir=False), name="brand")


@app.get("/{path:path}", include_in_schema=False)
def index(path: str):
    # One page app: every non-API address loads the interface
    if path.startswith("api/"):
        raise HTTPException(status_code=404)
    page = os.path.join(DIST_DIR, "index.html")
    if not os.path.exists(page):
        return JSONResponse({"detail": "Interface not built. Run: cd frontend && npm install && npm run build"},
                            status_code=503)
    return FileResponse(page, headers={"Cache-Control": "no-cache"})
