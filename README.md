# ♻ BinWise — Snap it. Sort it. NYC rules, instantly.

**🌐 Live app: [binwise-r55r.onrender.com](https://binwise-r55r.onrender.com)** · Built by **[Aditya Mahajan](https://www.linkedin.com/in/adityamahajan25)** and **[Chaahat Prasad](https://www.linkedin.com/in/chaahat-prasad/)**

Most New Yorkers want to sort their waste right, and most still get it wrong. A greasy pizza box in the
paper bin or a foam container in blue contaminates a whole load. NYC's rules are specific, they change
(curbside composting is now mandatory citywide), and nobody reads the flyer.

**BinWise** points a vision AI at whatever you're about to throw away and answers with NYC Department of
Sanitation (DSNY) rules: which bin, why, how to prep it, and, if it can't go curbside, the nearest place
that will take it.

<p align="center">
  <img src="docs/screenshots/scan.png" width="230" alt="Scan results: a coffee cup split into cup, lid and sleeve, each with its bin">
  <img src="docs/screenshots/near-me.jpg" width="420" alt="Near me: DSNY pickup days and a map of the nearest drop-off sites">
  <img src="docs/screenshots/impact.png" width="230" alt="Impact: 30-day chart, where items went and the dorm leaderboard">
</p>

## What it does

| | Section | What you get |
|---|---|---|
| 📷 | **Scan** | Live camera (crop, retake), barcode, voice or text → every item gets its bin from the verified DSNY rules, prep steps, the official source and check date, and an honest "how sure" label. Mixed items are split into parts and numbered on the photo. Barcodes look up packaging in Open Food Facts. |
| 📘 | **Guide** | 268 items built from the verified rules, searchable by name, brand, material, misspelling or question, with bin and material filters. Works offline, no AI call. |
| 📍 | **Near me** | Your **DSNY pickup days** for any NYC address, with **calendar reminders** the night before, plus a **map of the nearest drop-off sites** for food scraps, electronics, clothes and hazardous waste (live NYC Open Data). |
| 💬 | **Ask** | Questions answered from the verified rules and NYC data first ("where can I dispose of batteries?", "when is my next compost pickup?"), with sources and uncertainty labels. |
| 🎯 | **Quiz** | Daily challenge, three levels (the hardest is common myths), a timed round, mistake review and achievements. Every answer comes from the verified rules. |
| 🌱 | **Impact** | Personal dashboard (30-day chart, where your items went, your trickiest items), a **dorm & team leaderboard**, saved history, community totals. |

Every scan result for compost, e-waste, hazardous waste or clothes has a **"Find a drop-off near me"** button that opens the map, already filtered.

## How it works

```mermaid
flowchart LR
    U[📱 Photo / voice / text] --> F[Frontend<br/>vanilla JS, 11 languages,<br/>accessibility layer]
    F -->|/api/classify| B[FastAPI backend]
    B --> L{Rate limit ·<br/>cache · daily cap}
    L -->|cache miss| AI[Vision AI<br/>Gemini · Claude · OpenAI]
    AI -->|strict JSON schema| R[NYC DSNY rules prompt]
    L -->|AI down| D[Offline demo answers]
    B -->|/api/local| N[NYC Open Data + DSNY ArcGIS<br/>drop-off sites · pickup schedules]
    B --> DB[(Postgres<br/>accounts · history · teams)]
```

1. **You show it.** The browser shrinks the photo to 1024px before upload (fast on campus Wi-Fi).
2. **AI identifies it.** A vision model returns a strict JSON schema: items, bin, reason, prep steps, confidence and a plain-language scene description.
3. **NYC rules decide.** The prompt carries DSNY's actual rules, so answers are NYC-specific (cartons go blue, not green; greasy cardboard composts).
4. **You act on it.** Nearest drop-off, pickup day, reminders, and your dorm's leaderboard.

## Accessibility (built in, not bolted on)
**Blind & low-vision:** screen-reader first (landmarks, skip link, ARIA tabs with arrow keys, live regions announce results), a "What I see" scene description so you can confirm the AI saw the right object, voice input and read-aloud in your language, text up to 200%, high contrast, extra-readable spacing, full keyboard control with shortcuts (`/` search, `C` camera, `V` speak, `R` read, `Esc` stop).

**Deaf & hard-of-hearing:** nothing is audio-only. Everything spoken shows as on-screen captions, each bin has its own **vibration pattern**, and there's an optional screen flash and visual toasts.

**Colorblind:** every bin has a name, an icon *and* a unique pattern; color is never the only cue.

**Languages:** interface and AI answers in **11 languages**: English, Español, 中文, Русский, বাংলা, Kreyòl ayisyen, 한국어, العربية (right-to-left), Français, हिन्दी, मराठी. Switching language after a scan re-translates the results in place.

## Security & privacy
- **Photos are never stored.** Signed-in history keeps only the text query and the answer; users can delete one, clear all, or delete their account.
- Passwords hashed with **scrypt** + per-user salt; sessions are random 256-bit tokens in **HttpOnly, SameSite** cookies (only a SHA-256 of each token is stored).
- Rate-limited login, no email enumeration, users can only ever read their own data (tested).
- **Automatic AI failover:** every configured key/model is a route. When one hits its rate limit or daily quota, times out or goes down, it rests (1 min for rate limits, 1 h for daily quotas) and the next route answers: Flash-Lite → Gemini 3.6 Flash → Claude → OpenAI → offline answers. `/api/health` shows each route's status (keys masked).
- **Built for real traffic:** per-person rate limits, a 7-day answer cache (100 people asking about "pizza box" cost one AI call), a daily AI cap that falls back to offline answers, and stale-while-down caching for NYC data.

## Challenges we ran into
- **Speed.** Our first model "thought" before every answer, so scans took 20+ seconds. We benchmarked models on the free tier and switched to Gemini 3.1 Flash-Lite (~1-2 s), added a 20 s timeout with an offline fallback, and log each call's latency.
- **AI that says "I'm not sure."** Early versions confidently guessed at blurry photos. We added a confidence score, a "needs a better photo" path and a scene description so users can catch mistakes.
- **NYC open data is flaky.** Some endpoints return 503s at random, so the backend caches each dataset and keeps serving the last good copy when a source goes down.
- **Free-tier limits.** Caching identical questions per language plus a daily cap keep the app usable on a free AI tier even if it gets shared widely.
- **Accessibility across senses.** Every cue needed a twin: audio ↔ captions, color ↔ pattern + text, sound ↔ vibration + flash.

## Tech
FastAPI · SQLAlchemy (SQLite locally, Postgres in production) · **Gemini (free tier), Claude or OpenAI** vision models with structured JSON output · vanilla JS ES modules (no build step) · Leaflet (self-hosted) + OpenStreetMap · Web Speech, Vibration and Geolocation APIs · pytest · Render

## Project structure
```
binwise/
├── backend/
│   ├── main.py              # FastAPI app: mounts API + frontend
│   ├── config.py            # env settings and constants
│   ├── db.py                # models: users, sessions, scans, team memberships
│   ├── rules.py             # NYC rules prompt + strict JSON output schema
│   ├── demo.py              # offline fallback answers
│   ├── routes/
│   │   ├── api.py           # /api/health, /classify, /ask, /stats
│   │   ├── accounts.py      # sign up/in/out, history, delete account
│   │   ├── community.py     # teams, leaderboard, personal insights
│   │   └── local.py         # drop-off sites, pickup schedule, address lookup
│   └── services/
│       ├── ai.py            # Gemini / Claude / OpenAI with demo fallback
│       ├── limits.py        # rate limits, answer cache, daily AI cap
│       ├── auth.py          # scrypt passwords, session cookies
│       ├── local_data.py    # NYC Open Data + DSNY ArcGIS clients with caching
│       └── stats_store.py   # community totals
├── frontend/
│   ├── index.html  css/styles.css
│   └── js/  main · scan · guide · local · ask · quiz · impact · community · account
│            a11y (speech, captions, vibration) · i18n (11 languages) · guide-data
├── tests/                   # 151 pytest + 104 Node tests, run without an API key or internet
└── render.yaml              # one-click free deploy (web service + Postgres)
```

## Run it locally
```bash
git clone https://github.com/adityaya2507/binwise.git
cd binwise
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # add ONE key (Gemini is free, see below)
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```
Open http://localhost:8000. No key → demo mode. Tests: `pytest -q`.

| AI provider | Cost | Get a key | `.env` line |
|---|---|---|---|
| **Google Gemini** (default) | Free tier, no card | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `GEMINI_API_KEY=key1,key2` |
| Claude (Anthropic), optional backup | Paid (small signup credit) | [platform.claude.com](https://platform.claude.com) | `ANTHROPIC_API_KEY=...` |
| OpenAI, optional backup | Paid (prepaid credits) | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | `OPENAI_API_KEY=...` |

## Deploy your own (free)
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/adityaya2507/binwise)

Click, paste your `GEMINI_API_KEY`, and **Deploy Blueprint**. You get HTTPS (needed for camera, location and vibration), a free Postgres for accounts, and auto-deploys on every push. Free web services sleep after 15 idle minutes, and free databases expire after a while, so point `DATABASE_URL` at Supabase or Neon to keep data long-term.

## API
| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | provider, model, languages, today's AI usage |
| POST | `/api/classify` `{image?, text?, language, save?}` | items with bin, reason, prep steps, confidence, scene description |
| POST | `/api/ask` `{question, context?, language, lat?, lng?}` | `{answer, kind, rules, sources, uncertain, safety, sites}` |
| GET | `/api/barcode/{code}` | Open Food Facts product, listed packaging, inferred items with verified bins |
| GET | `/api/local/geocode?q=` | NYC address → coordinates |
| GET | `/api/local/sites?type=&lat=&lng=` | nearest `food_scraps` · `electronics` · `textiles` · `special_waste` sites |
| GET | `/api/local/schedule?lat=&lng=` | DSNY trash / recycling / compost / bulk days |
| POST | `/api/auth/signup` · `/login` · `/logout` | session cookie |
| GET / DELETE | `/api/history` · `/api/history/{id}` | your saved searches |
| GET · PUT · DELETE | `/api/me/team` | your dorm / team |
| GET | `/api/leaderboard` · `/api/me/insights` | team rankings · your dashboard |
| DELETE | `/api/account` `{password}` | deletes account + history |
| POST | `/api/quiz/daily` `{day, answers}` | your daily challenge, scored by the server (once per day) |
| GET | `/api/quiz/leaderboard` | team quiz board (team totals only, teams with 3+ players) |
| GET | `/api/rules` | every verified rule with its source and check date |
| GET · POST | `/api/admin/rules` · `/api/admin/rules/{id}` · `/api/admin/rules/changes/{id}/revert` | rules admins only (`RULES_ADMINS`): update a rule with an official nyc.gov source, or revert; page at `/admin/rules` |

## Roadmap
- QR stickers on dorm bins that open BinWise with that building's rules
- Push notifications for pickup days (beyond calendar reminders)
- Rules packs for other cities and campuses
- Building-manager view of the most often mis-sorted items

## Data sources
[DSNY recycling rules](https://www.nyc.gov/recycle) · [Open Food Facts](https://world.openfoodfacts.org) (product data, ODbL) · NYC Open Data: food scrap drop-off (`if26-z6xq`), electronics drop-off (`wshr-5vic`), DSNY special waste sites (`242c-ru4i`) · DSNY ArcGIS: textile drop-off locations, collection frequencies · [NYC GeoSearch](https://geosearch.planninglabs.nyc/) · map © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors

## Team
**Aditya Mahajan**, Computer Science @ NYU Tandon School of Engineering
[LinkedIn](https://www.linkedin.com/in/adityamahajan25) · [GitHub](https://github.com/adityaya2507) · am16218@nyu.edu

**Chaahat Prasad**
[LinkedIn](https://www.linkedin.com/in/chaahat-prasad/)

Started at the Concrete Canoe × OpenAI Student Collective at NYU Sustainability Hackday (December 2026). Built with AI pair-programming (Claude).

## License
MIT © 2026 Aditya Mahajan and Chaahat Prasad. See [LICENSE](LICENSE).
