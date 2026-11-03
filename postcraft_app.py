# ============================================================
#  POSTCRAFT — Desktop app
#  What the installed Postcraft.exe runs: the engine and web
#  server in the background, with an icon by the clock to open
#  or quit Postcraft. No console window.
#
#    Postcraft.exe               start and open the browser
#    Postcraft.exe --background  start quietly (used at sign-in)
# ============================================================

import os
import sys
import threading
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: E402  (sets up paths and output first)
import main  # noqa: E402
from core import autostart  # noqa: E402


def _tray_image():
    from PIL import Image
    from web.app import DIST_DIR
    return Image.open(os.path.join(DIST_DIR, "brand", "postcraft-icon-192.png"))


def run():
    background = "--background" in sys.argv

    # Opening Postcraft again just shows the one that's already running
    if main.already_running():
        if not background:
            webbrowser.open(main.URL)
        return

    server = main.prepare()
    server_thread = threading.Thread(target=server.run, name="web", daemon=True)
    server_thread.start()
    if not background:
        threading.Thread(target=main.open_when_ready, args=(server,), daemon=True).start()

    import pystray

    def open_app(icon=None, item=None):
        webbrowser.open(main.URL)

    def toggle_autostart(icon, item):
        autostart.set_enabled(not autostart.is_enabled())

    def quit_app(icon, item):
        server.should_exit = True
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Open Postcraft", open_app, default=True),
        pystray.MenuItem("Start when I sign in", toggle_autostart,
                         checked=lambda item: autostart.is_enabled(), visible=autostart.supported()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit Postcraft", quit_app),
    )
    icon = pystray.Icon("Postcraft", _tray_image(), "Postcraft", menu)
    icon.run()  # blocks until Quit

    server_thread.join(timeout=10)
    main.shutdown()


if __name__ == "__main__":
    run()
