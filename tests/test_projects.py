"""
Project lifecycle and scheduler, on a throwaway database. Posting is
replaced by a stand-in, so nothing is ever published.

    python tests/test_projects.py
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from unittest import mock

os.environ["POSTCRAFT_DATA_DIR"] = tempfile.mkdtemp(prefix="postcraft-test-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402,F401
from core import settings  # noqa: E402

for s in settings.SCHEMA:
    os.environ.pop(s.key, None)

from core import projects, scheduler  # noqa: E402
from core.tracker import db_conn, init_db  # noqa: E402

init_db()
results = []


def check(name, ok):
    results.append(("PASS" if ok else "FAIL", name))


def raises(fn, *args):
    try:
        fn(*args)
        return False
    except projects.ProjectError:
        return True


def new_project(name="Kente Night"):
    with db_conn() as conn:
        cur = conn.execute("INSERT INTO projects (name, project_type, created_at, status, caption_instagram) "
                           "VALUES (?, 'event', ?, 'ready', 'Original caption')", (name, datetime.now().isoformat()))
        pid = cur.lastrowid
        for i in range(2):
            conn.execute("INSERT INTO designs (file_path, file_hash, file_name, detected_at, status, project_id, sort_order) "
                         "VALUES (?, ?, ?, ?, 'ready', ?, ?)",
                         (f"x{pid}{i}.png", f"h{pid}{i}", f"slide {i + 1}.png", datetime.now().isoformat(), pid, str(i)))
    return pid


def status(pid):
    return projects.get_project(pid)["status"]


later = datetime.now() + timedelta(days=1)

# ---- state changes ----
p = new_project()
d = projects.get_project(p)
check("project lists its slides in order", [s["name"] for s in d["slides"]] == ["slide 1.png", "slide 2.png"])
check("editing saves the caption", projects.update_content(p, {"caption_instagram": "New caption"})["content"]["caption_instagram"] == "New caption")
check("unknown fields are ignored when editing", "status" not in projects.update_content(p, {"status": "posted"})["content"])
check("a blank name is refused", raises(projects.update_content, p, {"name": "  "}))
check("approve with a time schedules it", projects.approve(p, later)["status"] == "approved")
check("approve again reschedules", projects.approve(p, later + timedelta(hours=1))["scheduled_time"].endswith(
    (later + timedelta(hours=1)).strftime("%H:%M:%S")))
check("unschedule puts it back in review", projects.unschedule(p)["status"] == "ready")
check("unschedule a ready project is refused", raises(projects.unschedule, p))
check("reject", projects.reject(p)["status"] == "rejected")
check("approving a rejected project is refused", raises(projects.approve, p, later))
check("restore", projects.restore(p)["status"] == "ready")
with mock.patch("core.scheduling.next_best_slot", return_value=later):
    check("approve with no time uses the suggested slot", projects.approve(p)["scheduled_time"].startswith(later.strftime("%Y-%m-%dT%H")))

empty = new_project("No caption")
projects.update_content(empty, {"caption_instagram": "", "caption_facebook": ""})
check("a project with no caption can't be scheduled", raises(projects.approve, empty, later))

# ---- scheduler ----
posted_calls = []


def fake_post(results_for):
    def post_project(pid, platforms=("facebook", "instagram")):
        posted_calls.append(pid)
        r = results_for(pid)
        with db_conn() as conn:
            for platform in ("facebook", "instagram"):
                if r.get(platform):
                    conn.execute(f"UPDATE projects SET posted_{platform} = ? WHERE id = ?",
                                 (datetime.now().isoformat(), pid))
        return r
    return post_project


ok = new_project("Due now")
partial = new_project("Instagram fails")
bad = new_project("Both fail")
future = new_project("Tomorrow")
missed = new_project("Missed")
for pid in (ok, partial, bad):
    projects.approve(pid, datetime.now() - timedelta(minutes=1))
projects.approve(future, later)
projects.approve(missed, datetime.now() - timedelta(hours=7))

outcomes = {ok: {"facebook": "fb1", "instagram": "ig1"},
            partial: {"facebook": "fb2", "instagram": None},
            bad: {"facebook": None, "instagram": None}}
with mock.patch("core.meta_poster.post_project", side_effect=fake_post(lambda pid: outcomes[pid])), \
     mock.patch("core.scheduler._tell_telegram"):
    ran = scheduler.run_due()
    check("due projects are posted", sorted(ran) == sorted([ok, partial, bad, p]) or sorted(ran) == sorted([ok, partial, bad]))
    check("future projects wait", future not in ran and status(future) == "approved")
    check("successful post is marked posted", status(ok) == "posted" and not projects.get_project(ok)["post_error"])
    check("partial post is posted, with the problem noted",
          status(partial) == "posted" and "Instagram" in projects.get_project(partial)["post_error"])
    check("failed post is marked failed with a reason",
          status(bad) == "failed" and "Facebook" in projects.get_project(bad)["post_error"])
    check("a post missed by hours waits for the user",
          status(missed) == "failed" and "wasn't running" in projects.get_project(missed)["post_error"])
    check("nothing is posted twice", len(scheduler.run_due()) == 0)
    check("failed post can be retried", projects.approve(bad, later)["status"] == "approved"
          and projects.get_project(bad)["post_error"] is None)
    check("posted project can't be edited", raises(projects.update_content, ok, {"caption_instagram": "x"}))

# ---- crash while posting ----
crash = new_project("Crash")
with db_conn() as conn:
    conn.execute("UPDATE projects SET status = 'posting' WHERE id = ?", (crash,))
projects.recover_interrupted()
check("interrupted post isn't retried blindly", status(crash) == "failed" and "Check your Page" in projects.get_project(crash)["post_error"])

# ---- activity ----
kinds = {e["kind"] for e in projects.activity()}
check("activity shows ready, scheduled, posted and failed", {"ready", "scheduled", "posted", "failed"} <= kinds)

# ---- API rules ----
from fastapi.testclient import TestClient  # noqa: E402
from web.app import app  # noqa: E402

c = TestClient(app, base_url="http://127.0.0.1:8765")
fresh = new_project("API")
check("scheduling needs Facebook connected",
      c.post(f"/api/projects/{fresh}/approve", json={"time": later.strftime("%Y-%m-%dT%H:%M")}).status_code == 409)
settings.set("FACEBOOK_PAGE_TOKEN", "page-token")
settings.set("FACEBOOK_PAGE_ID", "42")
check("a past time is refused",
      c.post(f"/api/projects/{fresh}/approve", json={"time": "2020-01-01T10:00"}).status_code == 422)
r = c.post(f"/api/projects/{fresh}/approve", json={"time": later.strftime("%Y-%m-%dT%H:%M")})
check("approve through the API", r.status_code == 200 and r.json()["status"] == "approved")
check("editing an unknown field is refused", c.patch(f"/api/projects/{fresh}", json={"content": {"status": "x"}}).status_code == 422)
lists = c.get("/api/projects?view=review").json()
check("review list counts", set(lists["counts"]) == {"review", "scheduled", "posted", "problems", "rejected"})
check("rejecting a posted project is refused", c.post(f"/api/projects/{ok}/reject", json={}).status_code == 409)

for result, name in results:
    print(result, name)
sys.exit(any(r == "FAIL" for r, _ in results))
