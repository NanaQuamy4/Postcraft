# Postcraft

Finished designs in, ready posts out. Postcraft reads your flyers with AI, groups related designs into carousels, writes captions for Instagram, TikTok and Facebook, and posts them when you approve.

---

## Install

1. Install **Python 3.11 or newer** from https://www.python.org/downloads/. During setup, tick **"Add Python to PATH"**.
2. Open a terminal in this folder and run:

   ```
   pip install -r requirements.txt
   ```

## Run

```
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
| Key that encrypts your saved API keys | `data/secret.key`. Keep it with the database: without it, saved keys can't be read |
| Activity log | `logs/agent.log` |

To move Postcraft to another computer, copy the whole `data` folder.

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

Environment overrides: `POSTCRAFT_PORT` (default 8765), `POSTCRAFT_DATA_DIR` (default `./data`) and `POSTCRAFT_NO_BROWSER=1`.
