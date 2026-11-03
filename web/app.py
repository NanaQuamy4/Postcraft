# ============================================================
#  POSTCRAFT — Web App
#  Serves the interface and the API it talks to.
#  Listens on this computer only (127.0.0.1).
# ============================================================

import os
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core import projects, settings
from web import bucket
from web.checks import TESTS, run_test

# Built interface (frontend/ → npm run build → web/dist)
DIST_DIR = os.path.join(os.path.dirname(__file__), "dist")
VERSION = "0.3.0"

@asynccontextmanager
async def lifespan(_app):
    # Safe to repeat: main.py does this too, but the app may be started on its own
    from core.tracker import init_db
    settings.init()
    init_db()
    yield


app = FastAPI(title="Postcraft", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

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
        content_type = request.headers.get("content-type") or ""
        if content_type.startswith("multipart/form-data"):
            # Forms from other sites can send multipart without asking; they can't add this header
            if request.headers.get("x-postcraft") != "1":
                return JSONResponse({"detail": "Forbidden"}, status_code=403)
        elif request.method != "DELETE" and not content_type.startswith("application/json"):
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
        "counts": {name: len(projects.list_projects(statuses)) for name, statuses in _LISTS.items()},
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

    # Start Telegram alerts now rather than at the next restart
    if to_save.get("TELEGRAM_BOT_TOKEN"):
        import threading
        from core.telegram_bot import get_chat_id, start_bot
        if not get_chat_id():
            notices.append("Now open your bot in Telegram and send /start to link it.")
        threading.Thread(target=start_bot, daemon=True).start()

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
#  Bucket
# ------------------------------------------------------------

@app.get("/api/bucket")
def bucket_list():
    return bucket.list_items()


@app.post("/api/bucket")
async def bucket_upload(files: list[UploadFile] = File(...)):
    if len(files) > bucket.MAX_FILES_PER_UPLOAD:
        raise HTTPException(status_code=413, detail=f"Upload up to {bucket.MAX_FILES_PER_UPLOAD} files at a time")
    results = []
    for f in files:
        data = await f.read(bucket.MAX_FILE_SIZE_BYTES + 1)
        results.append(bucket.save_upload(f.filename or "design", data))
    added = [r.pop("path") for r in results if r["result"] == "added"]
    if added:
        bucket.queue.add(added)
    return {"results": results, **bucket.list_items()}


@app.post("/api/bucket/{design_id}/retry")
def bucket_retry(design_id: int):
    if not bucket.retry(design_id):
        raise HTTPException(status_code=409, detail="This design can't be retried")
    return bucket.list_items()


@app.delete("/api/bucket/{design_id}")
def bucket_remove(design_id: int):
    if not bucket.remove(design_id):
        raise HTTPException(status_code=409, detail="Only designs that couldn't be analyzed can be removed")
    return bucket.list_items()


@app.get("/api/designs/{design_id}/thumb")
def design_thumb(design_id: int):
    path = bucket.thumbnail(design_id)
    if not path:
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/designs/{design_id}/image")
def design_image(design_id: int):
    path = bucket.design_file(design_id)
    if not path:
        raise HTTPException(status_code=404)
    return FileResponse(path, headers={"Cache-Control": "max-age=86400"})


# ------------------------------------------------------------
#  Review, scheduling and activity
# ------------------------------------------------------------

_LISTS = {
    "review": ("ready",),
    "scheduled": ("approved", "posting"),
    "posted": ("posted",),
    "problems": ("failed",),
    "rejected": ("rejected",),
}


def _project_call(fn, *args):
    try:
        return fn(*args)
    except projects.ProjectError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.get("/api/projects")
def project_list(view: str = "review"):
    if view not in _LISTS and view != "all":
        raise HTTPException(status_code=400, detail="Unknown list")
    counts = {name: len(projects.list_projects(statuses)) for name, statuses in _LISTS.items()}
    return {"projects": projects.list_projects(None if view == "all" else _LISTS[view]), "counts": counts}


@app.get("/api/projects/{project_id}")
def project_detail(project_id: int):
    return _project_call(projects.get_project, project_id)


class ProjectEdit(BaseModel):
    content: dict[str, str]


@app.patch("/api/projects/{project_id}")
def project_edit(project_id: int, body: ProjectEdit):
    unknown = set(body.content) - set(projects.EDITABLE)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Can't edit: {', '.join(sorted(unknown))}")
    return _project_call(projects.update_content, project_id, body.content)


class ApproveRequest(BaseModel):
    # Local time from the browser, e.g. "2026-11-04T19:00". None = suggested slot.
    time: str | None = None


@app.post("/api/projects/{project_id}/approve")
def project_approve(project_id: int, body: ApproveRequest):
    when = None
    if body.time:
        try:
            when = datetime.fromisoformat(body.time).replace(tzinfo=None)
        except ValueError:
            raise HTTPException(status_code=422, detail="That time isn't valid")
        if when < datetime.now().replace(second=0, microsecond=0):
            raise HTTPException(status_code=422, detail="That time has already passed. Use Post now instead.")
    _require_facebook()
    return _project_call(projects.approve, project_id, when)


@app.post("/api/projects/{project_id}/post-now")
def project_post_now(project_id: int, body: dict | None = None):
    from core import scheduler
    _require_facebook()
    return _project_call(scheduler.post_now, project_id)


def _require_facebook():
    if not (settings.is_set("FACEBOOK_PAGE_TOKEN") and settings.is_set("FACEBOOK_PAGE_ID")):
        raise HTTPException(status_code=409, detail="Connect Facebook & Instagram in Settings before scheduling posts.")


@app.post("/api/projects/{project_id}/unschedule")
def project_unschedule(project_id: int, body: dict | None = None):
    return _project_call(projects.unschedule, project_id)


@app.post("/api/projects/{project_id}/reject")
def project_reject(project_id: int, body: dict | None = None):
    return _project_call(projects.reject, project_id)


@app.post("/api/projects/{project_id}/restore")
def project_restore(project_id: int, body: dict | None = None):
    return _project_call(projects.restore, project_id)


@app.get("/api/schedule/suggest")
def schedule_suggest():
    from core.scheduling import suggest_slot
    s = suggest_slot()
    return {"time": s["time"].isoformat(timespec="minutes"), "why": s["why"], "context": s["context"]}


@app.get("/api/calendar")
def calendar(start: str, end: str):
    """Scheduled and posted projects between two local dates (YYYY-MM-DD)."""
    items = []
    for p in projects.list_projects(("approved", "posting", "posted", "failed"), limit=1000):
        when = p["posted_instagram"] or p["posted_facebook"] or p["scheduled_time"]
        if when and start <= when[:10] <= end:
            items.append({**p, "when": when})
    return {"items": sorted(items, key=lambda i: i["when"])}


@app.get("/api/activity")
def activity():
    return {"events": projects.activity()}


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
