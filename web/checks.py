# ============================================================
#  POSTCRAFT — Connection Tests
#  Behind the "Test" buttons in the setup wizard and Settings.
#  Each test makes one cheap read-only call and says plainly
#  whether the key works.
# ============================================================

import requests

from core import settings

TIMEOUT = 15


def _result(ok: bool, message: str) -> dict:
    return {"ok": ok, "message": message}


def _http_error(provider: str, r: requests.Response) -> dict:
    if r.status_code in (401, 403):
        return _result(False, f"{provider} rejected this key. Check it was copied in full.")
    return _result(False, f"{provider} answered with an error ({r.status_code}). Try again in a minute.")


def test_gemini(key: str) -> dict:
    import google.genai as genai
    try:
        client = genai.Client(api_key=key, http_options=genai.types.HttpOptions(timeout=TIMEOUT * 1000))
        available = {m.name.split("/")[-1] for m in client.models.list()}
    except Exception as e:
        text = str(e)
        if "API_KEY_INVALID" in text or "API key not valid" in text or "PERMISSION_DENIED" in text:
            return _result(False, "Google rejected this key. Check it was copied in full.")
        return _result(False, f"Couldn't reach Gemini: {text[:120]}")
    wanted = settings.get("GEMINI_MODEL")
    if not any(m in available for m in wanted):
        return _result(True, "Key works, but none of your Gemini models were found. Update them under AI providers.")
    return _result(True, "Gemini key works.")


def test_groq(key: str) -> dict:
    r = requests.get("https://api.groq.com/openai/v1/models",
                     headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)
    if r.status_code != 200:
        return _http_error("Groq", r)
    available = {m["id"] for m in r.json().get("data", [])}
    retired = [m for m in (settings.get("GROQ_VISION_MODEL"), settings.get("GROQ_TEXT_MODEL")) if m not in available]
    if retired:
        return _result(True, f"Key works, but Groq no longer offers: {', '.join(retired)}. Pick a new model under AI providers.")
    return _result(True, "Groq key works.")


def test_openrouter(key: str) -> dict:
    r = requests.get("https://openrouter.ai/api/v1/key",
                     headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)
    if r.status_code != 200:
        return _http_error("OpenRouter", r)
    return _result(True, "OpenRouter key works.")


def test_facebook(token: str) -> dict:
    from core.meta_poster import META_API
    r = requests.get(f"{META_API}/me", params={"fields": "id,name", "access_token": token}, timeout=TIMEOUT)
    if r.status_code != 200:
        err = r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}
        if err.get("code") == 190:
            return _result(False, "This Facebook token has expired or was revoked. Generate a new Page token.")
        return _http_error("Facebook", r)
    data = r.json()
    page_id = settings.get("FACEBOOK_PAGE_ID")
    if not page_id or data.get("id") == page_id:
        return _result(True, f"Connected to “{data.get('name')}”.")

    # A personal token is fine if this person manages the Page: saving swaps it for the Page token
    page = requests.get(f"{META_API}/{page_id}", params={"fields": "name,access_token", "access_token": token},
                        timeout=TIMEOUT).json()
    if page.get("access_token"):
        return _result(True, f"Works. This is {data.get('name')}'s personal token. When you save it, Postcraft "
                             f"swaps it for the “{page.get('name')}” Page token, which doesn't expire.")
    return _result(False, f"This token belongs to {data.get('name')}, who can't post to the Page ID you entered. "
                          "Check the Page ID, or use a token from an account that manages the Page.")


def test_telegram(token: str) -> dict:
    r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=TIMEOUT)
    if r.status_code != 200:
        return _http_error("Telegram", r)
    return _result(True, f"Connected to @{r.json()['result']['username']}.")


TESTS = {
    "GEMINI_API_KEY": test_gemini,
    "GROQ_API_KEY": test_groq,
    "OPENROUTER_API_KEY": test_openrouter,
    "FACEBOOK_PAGE_TOKEN": test_facebook,
    "TELEGRAM_BOT_TOKEN": test_telegram,
}


def run_test(key_name: str, candidate: str | None) -> dict:
    """Test a key the user just typed, or the saved one if nothing was typed."""
    test = TESTS.get(key_name)
    if not test:
        return _result(False, "There's no test for this setting.")
    value = (candidate or "").strip() or settings.get_raw(key_name)
    if not value:
        return _result(False, "Enter a key first.")
    try:
        return test(value)
    except requests.RequestException:
        return _result(False, "Couldn't connect. Check your internet connection and try again.")
    except Exception as e:
        return _result(False, f"Test failed: {str(e)[:120]}")
