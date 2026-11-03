# Postcraft

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)

**Website and download:** https://nanaquamy4.github.io/Postcraft/

Finished designs in, ready posts out. Postcraft reads your flyers with AI, groups related designs into carousels, writes captions for Instagram, TikTok and Facebook, and posts them when you approve.

---

## Install

Run **Postcraft-Setup.exe**. It installs Postcraft for your Windows account (no admin rights, no Python needed), adds it to the Start menu and desktop, and can start it when you sign in so scheduled posts go out whenever your PC is on.

Postcraft then sits as an icon by the clock: click it to open Postcraft, right-click to switch off starting at sign-in or to quit.

Windows may show "Windows protected your PC" the first time, because the installer isn't code-signed yet. Click **More info → Run anyway**.

## Run from the source code

Needs Python 3.11 or newer:

```
pip install -r requirements.txt
python main.py
```

Postcraft opens in your browser at http://127.0.0.1:8765. The first time, a setup wizard asks for:

- **Your brand:** name, handles and who your posts should reach
- **At least one AI key:** Gemini has a free tier at https://aistudio.google.com/apikey
- **Facebook and Instagram details** (optional at first, needed to post)

Everything can be changed later under **Settings**. You never need to edit code or config files.

---

## Where things are kept

| What | Where |
|---|---|
| Settings, designs and post history | `data/posted.db` |
| Uploaded designs | `data/bucket/` |
| Key that encrypts your saved API keys | `data/secret.key`. Keep it with the database: without it, saved keys can't be read |
| Activity log | `logs/agent.log` |

The installed app keeps these under `%LOCALAPPDATA%\Postcraft`; running from source keeps them in this folder. Uninstalling leaves them in place. To move Postcraft to another computer, copy the whole `data` folder.

Older installs that used a `.env` file still work: its values are copied into the app on first run.

---

## For developers

| Folder | Contents |
|---|---|
| `core/` | The engine: AI analysis, grouping, captions, posting, settings store (`core/settings.py`) |
| `web/app.py` | API and server for the interface (FastAPI) |
| `frontend/` | Interface source (React + TypeScript + Vite) |
| `web/dist/` | Built interface, committed so installs don't need Node |

Working on the interface needs Node 20+:

```
cd frontend
npm install
npm run dev      # live-reloading interface at http://localhost:5173 (keep python main.py running)
npm run build    # writes web/dist; commit the result
```

To add a setting, add it to `SCHEMA` in `core/settings.py` and to `SETTING_KEYS` in `frontend/src/api.ts`. It then appears in Settings automatically.

Building the installer needs Inno Setup (https://jrsoftware.org/isdl.php) as well:

```
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

This builds the interface, `dist/Postcraft/Postcraft.exe` (PyInstaller, Python bundled) and `packaging/Output/Postcraft-Setup-<version>.exe`. When releasing, bump the version in `web/app.py`, `packaging/version_info.txt` and `packaging/postcraft.iss`.

Tests: `python tests/test_projects.py`, `python tests/test_page_token.py` and `python tests/ui_smoke.py` (needs `pip install playwright`; uses the installed Edge).

Environment overrides: `POSTCRAFT_PORT` (default 8765), `POSTCRAFT_HOME` (all of Postcraft's files), `POSTCRAFT_DATA_DIR` (just the data) and `POSTCRAFT_NO_BROWSER=1`.

---

## Contributing

Bug reports, setup-guide fixes and code are all welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem, please follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

## License

Copyright (C) 2026 Williams Boampong

Postcraft is free software, licensed under the [GNU Affero General Public License v3.0](LICENSE). In short: you can use, change and share it freely. If you share a changed version, or run one as an online service for other people, you must make your source code available under the same license.
