# ============================================================
#  POSTCRAFT — Start with Windows
#  Uses the per-user "Run" entry, so it needs no admin rights
#  and shows up in Windows Settings → Apps → Startup, where it
#  can also be switched off.
# ============================================================

import sys

from config import FROZEN

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_NAME = "Postcraft"


def supported() -> bool:
    """Only the installed app can start itself (there's no .exe when running from source)."""
    return FROZEN and sys.platform == "win32"


def _command() -> str:
    # --background: start quietly in the tray instead of opening the browser
    return f'"{sys.executable}" --background'


def is_enabled() -> bool:
    if not supported():
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY) as key:
            value, _ = winreg.QueryValueEx(key, _NAME)
        return bool(value)
    except OSError:
        return False


def set_enabled(enabled: bool) -> None:
    if not supported():
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, _NAME, 0, winreg.REG_SZ, _command())
        else:
            try:
                winreg.DeleteValue(key, _NAME)
            except FileNotFoundError:
                pass
