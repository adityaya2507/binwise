# ♻ BinWise — Snap it. Sort it. NYC rules, instantly.

**🌐 Live app: [binwise-r55r.onrender.com](https://binwise-r55r.onrender.com)** · Built by **[Aditya Mahajan](https://www.linkedin.com/in/adityamahajan25)** (NYU Tandon, CS '30) with help from **[Chaahat Prasad](https://www.linkedin.com/in/chaahat-prasad/)**

Most New Yorkers want to sort their waste right, and most still get it wrong. A greasy pizza box in the
paper bin or a foam container in blue contaminates a whole load. NYC's rules are specific, change over time
(composting became mandatory citywide), and nobody reads the flyer.

**BinWise** uses an OpenAI vision model plus NYC Department of Sanitation (DSNY) rules to tell you exactly
which bin every item goes in, from a photo or a few typed words.

## Features

### Sorting
- 📷 **Photo, voice or text**: snap, upload, drag, paste, *say it out loud*, or type it.
- 🧩 **Multi-item + part splitting**: a coffee cup becomes cup → trash, lid → blue, sleeve → green.
- 🗽 **Real NYC rules (DSNY)**: blue / green / brown bins, trash, special drop-off (e-waste, batteries), donate.
- 🧼 Prep steps, the common mistake for each item, and a confidence meter that flags uncertain answers.
- 💬 Follow-up questions on any scan, plus a full **Ask** tab.
- 🎯 **Quiz** game, 🌱 **Impact** tracker (streak, items kept out of landfill), 🏙 community counter.
- 🛟 **Never-dies demo**: no key or API down → offline answers.

### Accessibility (built in, not bolted on)
**Blind & low-vision**
- Screen-reader first: semantic landmarks, skip link, ARIA tabs with arrow-key navigation, live regions that announce results.
- "What I see" scene description, so blind users can confirm the AI identified the right object.
- Voice input 🎤 and **read-aloud** (auto-read option) in the selected language.
- Text size 100–200%, high-contrast mode, extra-readable spacing, visible focus everywhere.
- Full keyboard control + shortcuts (`/` search, `C` camera, `V` speak, `R` read, `Esc` stop).

**Deaf & hard-of-hearing**
- No information is audio-only. Everything spoken shows as **on-screen captions (CC)**.
- **Distinct vibration pattern per bin** (feel the answer), optional **screen flash** on results, visual toasts for every alert.

**Colorblind**
- Every bin has a name, an icon *and* a unique pattern (dots, lines, waves, zigzag, cross); color is never the only cue.

**Motion-sensitive**: reduce-motion setting (also respects the OS setting).

### Accounts & saved history
- Sign up with email + password to save every search and see it on any device; works fine without an account too.
- Passwords hashed with **scrypt** + per-user salt; sessions are random 256-bit tokens in **HttpOnly, SameSite** cookies (only a SHA-256 of each token is stored).
- Login is rate-limited, error messages don't reveal which emails exist, and users only ever see their own history.
- **Privacy:** photos are never stored, only the text query and the answer. Users can delete single searches, clear all, or delete their account (password required).

### Languages
Full interface + AI answers in **11 languages**: English, Español, 中文, Русский, বাংলা, Kreyòl ayisyen, 한국어, العربية (right-to-left layout), Français, हिन्दी, मराठी. Auto-detects the browser language.

## Project structure
```
binwise/
├── backend/
│   ├── main.py            # FastAPI app: mounts API + frontend
│   ├── config.py          # env settings, constants, languages
│   ├── schemas.py         # request models
│   ├── db.py              # SQLAlchemy models: users, sessions, scans
│   ├── rules.py           # NYC rules prompt + strict JSON output schema
│   ├── demo.py            # offline fallback answers
│   ├── routes/api.py      # /api/health, /classify, /ask, /stats
│   ├── routes/accounts.py # sign up/in/out, history, delete account
│   └── services/
│       ├── ai.py          # Gemini / Claude / OpenAI calls with demo fallback
│       ├── limits.py      # rate limits, answer cache, daily AI cap
│       ├── auth.py        # scrypt passwords, session cookies
│       └── stats_store.py # community stats (thread-safe JSON store)
├── frontend/
│   ├── index.html
│   ├── css/styles.css
│   └── js/
│       ├── main.js        # boot, tabs, settings dialog, shortcuts
│       ├── scan.js        # photo/voice/text → results
│       ├── ask.js  quiz.js  impact.js  account.js
│       ├── a11y.js        # speech, captions, vibration, flash, announcements
│       ├── i18n.js        # 11-language UI strings
│       ├── state.js  api.js  ui.js  constants.js
├── tests/                 # pytest suite, runs without an API key
└── render.yaml            # one-click free deploy
```

## Tech
FastAPI · **Gemini (free tier), Claude or OpenAI** vision models with structured JSON output · vanilla JS ES modules (no build step) · Web Speech API · Vibration API

## Run it
```bash
git clone https://github.com/adityaya2507/binwise.git
cd binwise
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # add ONE key (Gemini is free, see below)
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```
Open http://localhost:8000. No key → demo mode. Tests: `pip install pytest && pytest -q`.

Voice input works best in Chrome/Edge/Safari. Phone camera + vibration need the app served over HTTPS (deploy to Render/Railway) or opened on localhost.

## Getting a free API key
BinWise works with any one of these. Put the key in `.env`:

| Provider | Cost | Get a key | `.env` line |
|---|---|---|---|
| **Google Gemini** (recommended) | Free tier, no card | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `GEMINI_API_KEY=...` |
| Claude (Anthropic) | Paid (small signup credit) | [platform.claude.com](https://platform.claude.com) | `ANTHROPIC_API_KEY=...` |
| OpenAI | Paid (prepaid credits) | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | `OPENAI_API_KEY=...` |

The terminal prints which provider is active on startup, and `/api/health` reports it too.

## Put it online for everyone (free)
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/adityaya2507/binwise)

1. Click the button above and sign in to Render with GitHub.
2. When it asks for `GEMINI_API_KEY`, paste your key, then click **Deploy Blueprint**.
3. In a few minutes you'll get a public link like `https://binwise.onrender.com`. HTTPS is included, so the phone camera and vibration work.

Free-plan notes: the app sleeps after 15 minutes without visitors, and the first visit after that takes a few seconds to wake it up. Community stats reset when it restarts. Accounts and saved history live in the free Render Postgres database the Blueprint creates. Render's free databases expire after a while (check your dashboard), so upgrade it or point `DATABASE_URL` at another Postgres (e.g. Supabase or Neon free tiers) to keep data long-term.

### Built to survive real traffic
- **Per-person rate limits**: 10 scans and 15 questions per minute per visitor (HTTP 429 with a friendly message after that).
- **Answer cache**: identical questions and photos are answered from memory for 7 days, so "pizza box" costs one AI call, not hundreds.
- **Daily AI cap** (`DAILY_AI_LIMIT`, default 1000): protects the free quota; after it, visitors get offline answers instead of errors.
- **Graceful fallback**: if the AI provider is down or rate-limited, the app keeps working with offline answers.

## API
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/health` | – | demo mode flag, model, languages |
| POST | `/api/classify` | `{image?: dataURL, text?: string, language}` | items with bin, reason, prep steps, confidence |
| POST | `/api/ask` | `{question, context?, language}` | `{answer}` |
| GET/POST | `/api/stats` | `{bins: [...]}` | community totals |
| POST | `/api/auth/signup` · `/login` · `/logout` | `{email, password}` | sets session cookie |
| GET | `/api/auth/me` | – | current user or null |
| GET / DELETE | `/api/history` · `/api/history/{id}` | – | your saved searches |
| DELETE | `/api/account` | `{password}` | deletes account + history |

`/api/classify` also returns `scene_description` (for blind users) and `fun_fact`.

## Roadmap
- Rules packs for other cities (and campus-specific bins)
- QR stickers on bins → opens BinWise for that location
- Dorm vs dorm leaderboards
- Building-manager dashboard showing which items are most often mis-sorted

Rules sources: [nyc.gov/recycle](https://www.nyc.gov/recycle), [nyc.gov/compost](https://www.nyc.gov/compost).

## Team
**Aditya Mahajan** (creator), Computer Science @ NYU Tandon School of Engineering
[LinkedIn](https://www.linkedin.com/in/adityamahajan25) · [GitHub](https://github.com/adityaya2507) · am16218@nyu.edu

**Chaahat Prasad** (contributor)
[LinkedIn](https://www.linkedin.com/in/chaahat-prasad/)

Started at the Concrete Canoe × OpenAI Student Collective at NYU Sustainability Hackday (December 2026). Built with AI pair-programming (Claude).

## License
MIT © 2026 Aditya Mahajan. See [LICENSE](LICENSE).
