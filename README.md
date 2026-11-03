# 🎨 Williams Design Agent — Setup Guide

## What This Does
Automatically watches your design folder, reads new flyers using AI,
and generates platform-specific captions for Instagram, TikTok, and Facebook.

---

## STEP 1 — Install Python
Download from: https://www.python.org/downloads/
✅ During install, CHECK the box that says "Add Python to PATH"

---

## STEP 2 — Install the required libraries
Open Command Prompt (search "cmd" in Windows start menu) and run:

```
pip install google-generativeai watchdog Pillow
```

---

## STEP 3 — Get your Google Gemini API Key
1. Go to https://aistudio.google.com/apikey
2. Sign in with your Google account
3. Click "Create API Key" and select your project
4. Copy the key

---

## STEP 4 — Configure the agent
Open the file `config.py` and update:

- `WATCH_FOLDER` → path to your design folder e.g. `r"C:\Users\Williams\Desktop\Designs"`
- `GEMINI_API_KEY` → paste your API key here
- `BRAND_NAME` → your brand or business name
- `BRAND_INSTAGRAM` → your Instagram handle
- `BRAND_TIKTOK` → your TikTok handle

---

## STEP 5 — Run the agent
In Command Prompt, navigate to the project folder:

```
cd path\to\design_agent
python main.py
```

---

## STEP 6 — Test it
Drop any design image (.jpg, .png) into your watched folder.
The agent will automatically detect it, analyze it, and print captions!

---

## Folder Structure
```
design_agent/
├── main.py              ← Run this to start
├── config.py            ← Your settings go here
├── requirements.txt     ← Libraries list
├── core/
│   ├── watcher.py       ← Folder monitor
│   ├── analyzer.py      ← AI vision + caption generator
│   └── tracker.py       ← Database (tracks posted designs)
├── data/
│   └── posted.db        ← Auto-created database
└── logs/
    └── agent.log        ← Activity logs
```

---

## Coming in Phase 2
- Auto-posting to Instagram, Facebook, TikTok
- Review dashboard before posting
- Scheduling posts for best times
