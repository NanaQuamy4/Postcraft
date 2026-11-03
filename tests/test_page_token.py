"""
Checks to_page_token() against simulated Facebook responses: no network,
and a temporary data folder so real settings are never touched.

    python tests/test_page_token.py
"""
import os
import sys
import tempfile
from unittest import mock

os.environ["POSTCRAFT_DATA_DIR"] = tempfile.mkdtemp(prefix="postcraft-test-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402,F401  (loads .env, which is then hidden below)
from core import settings  # noqa: E402
import core.meta_poster as mp  # noqa: E402

for s in settings.SCHEMA:
    os.environ.pop(s.key, None)


class FakeResponse:
    def __init__(self, data):
        self._data = data
        self.status_code = 200

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


def fake_facebook(pages=(), can_post=True):
    """Tokens: "user" never expires, "short" expires, "page-*" is a Page token, "dead" is revoked."""
    def get(url, params=None, timeout=None):
        if url.endswith("/debug_token"):
            t = params["input_token"]
            return FakeResponse({"data": {"is_valid": t != "dead", "type": "PAGE" if t.startswith("page") else "USER",
                                          "expires_at": 3600 if t == "short" else 0}})
        if url.endswith("/oauth/access_token"):
            return FakeResponse({"access_token": "user"})
        if url.endswith("/me/accounts"):
            return FakeResponse({"data": list(pages)})
        page = url.rsplit("/", 1)[1]
        if not can_post:
            return FakeResponse({"id": page, "error": {"message": "missing permission"}})
        return FakeResponse({"id": page, "name": f"Studio {page}", "access_token": f"page-{page}",
                             "instagram_business_account": {"id": f"ig-{page}"}})
    return get


def run(token, page_id="", app=True, **facebook):
    for key in ("FACEBOOK_PAGE_TOKEN", "INSTAGRAM_BUSINESS_ID"):
        settings.set(key, "")
    settings.set("META_APP_ID", "1" if app else "")
    settings.set("META_APP_SECRET", "s" if app else "")
    settings.set("FACEBOOK_PAGE_ID", page_id)
    settings.set("FACEBOOK_PAGE_TOKEN", token)
    with mock.patch.object(mp.requests, "get", side_effect=fake_facebook(**facebook)):
        return mp.to_page_token(token)


CASES = [
    ("personal token becomes the Page token",
     lambda: run("user", "42"),
     lambda tok, msg: tok == "page-42" and settings.get("FACEBOOK_PAGE_TOKEN") == "page-42"
     and settings.get("INSTAGRAM_BUSINESS_ID") == "ig-42" and "doesn't expire" in msg),
    ("short-lived token is extended first",
     lambda: run("short", "42"),
     lambda tok, msg: tok == "page-42" and "doesn't expire" in msg),
    ("Page token is left alone",
     lambda: run("page-42", "42"),
     lambda tok, msg: tok == "page-42" and msg == "Already a Page token."),
    ("revoked token is reported",
     lambda: run("dead", "42"),
     lambda tok, msg: tok is None and "expired" in msg and settings.get("FACEBOOK_PAGE_TOKEN") == "dead"),
    ("missing Page ID is filled when there's one Page",
     lambda: run("user", pages=[{"id": "7", "name": "Only"}]),
     lambda tok, msg: tok == "page-7" and settings.get("FACEBOOK_PAGE_ID") == "7"),
    ("several Pages ask which one",
     lambda: run("user", pages=[{"id": "7", "name": "A"}, {"id": "8", "name": "B"}]),
     lambda tok, msg: tok is None and "A, B" in msg and settings.get("FACEBOOK_PAGE_ID") == ""),
    ("no permission to post is explained",
     lambda: run("user", "42", can_post=False),
     lambda tok, msg: tok is None and "pages_manage_posts" in msg and settings.get("FACEBOOK_PAGE_TOKEN") == "user"),
    ("without app ID/secret it doesn't promise a permanent token",
     lambda: run("short", "42", app=False),
     lambda tok, msg: tok == "page-42" and "doesn't expire" not in msg and "app ID" in msg),
]

failed = 0
for name, act, ok in CASES:
    tok, msg = act()
    passed = ok(tok, msg)
    failed += not passed
    print("PASS" if passed else "FAIL", name, "" if passed else f"→ {tok!r}, {msg!r}")
sys.exit(1 if failed else 0)
