# BinWise 2.0: performance and operating costs

11 December 2026. **Nothing here has been bought or switched on.** Every paid option needs Aditya's
approval. Prices were checked on 11 Dec 2026 from the providers' pricing pages and docs, and can change.

## What already keeps costs down

- **Rules before AI.** The verified rules engine decides every bin. The AI only identifies what an
  item is. Most assistant questions ("can I recycle a pizza box?", "where do batteries go?", "when
  is my pickup?") are answered from the rules, NYC Open Data and DSNY's data, with no AI call
  (checked live: these answered in 0.1–0.3 s).
- **Barcode answers** come from Open Food Facts plus the rules, with no AI call. Lookups are cached for 7 days.
- **AI answer cache** (2,000 entries) for repeated text questions and re-translations.
- **Limits:** 10 scans and 15 questions per minute per person, and a server-wide cap of 1,000 AI calls
  a day (`DAILY_AI_LIMIT`). After the cap, honest demo answers are shown instead of new spending.
- **Retries:** one retry, then failover to the second Gemini route (two routes configured). A route
  that fails rests for a cooldown instead of being hammered.
- **Images** are shrunk on the phone to at most 1024 px JPEG (typically 100–250 KB) before upload,
  and sent with low detail.
- **Frontend:** no framework, about 365 KB of app files uncompressed (about 77 KB gzipped for
  HTML/CSS/JS, about 10 KB for the 268-item guide). Since this change, responses are gzip-compressed
  by the server. After the first visit the service worker serves the app from the device.
- **NYC data:** drop-off site lists are cached for 12 hours and pickup schedules for 7 days on the
  server. If a source is down, the last good copy is served.
- **Database:** small indexed tables, and each user's history is capped at 1,000 entries.

## Assumptions for the estimates

| Assumption | Value | Why |
|---|---|---|
| Activity per daily user | 3 photo scans, 1 text scan, 2 questions, of which about 30% need the AI | a guess; to be replaced by real usage once there is traffic |
| AI model | Gemini 3.1 Flash-Lite, paid tier list price **$0.25 per 1M input tokens, $1.50 per 1M output tokens** | Google's announced price for 3.1 Flash-Lite |
| Photo scan tokens | about 2,800 input (≈1,250 rules prompt + ≈375 schema + ≈1,100 for the image, assuming a 1024 px image is about 4 image tiles) + about 300 output | measured prompt length; image tokens are an estimate |
| Text scan / AI question | about 1,700 / 2,500 input, 250 / 300 output | measured prompt lengths |
| Traffic per user-day | about 0.3 MB from the server on average (first visit about 450 KB, later visits mostly served from the device) | measured file sizes |

Cost per AI call ≈ $0.0012 (photo), $0.0008 (text scan), $0.0011 (question). Per daily user that
comes to **about $0.005 a day on the paid tier**.

## Estimates per month

| | 100 daily users | 1,000 daily users | 10,000 daily users |
|---|---|---|---|
| AI calls per day | ≈ 460 | ≈ 4,600 | ≈ 46,000 |
| **AI: Gemini free tier** | $0 (fits under the 1,000/day cap) | not possible: above BinWise's own cap and likely above Google's free quota | not possible |
| **AI: Gemini paid tier** | ≈ $15 | ≈ $150 | ≈ $1,500 |
| **Hosting: Render** | $0 on Free (sleeps after 15 min idle, about 50 s first load) or **$7** Starter (always on) | $7 Starter, or $25 Standard if CPU is tight | ≈ $50–85 (two Standard instances or one Pro) |
| **Bandwidth: Render** | within the included allowance | ≈ $0–1 (about 9 GB; overage $0.15/GB) | ≈ $13 (about 90 GB) |
| **Database: Neon** | $0 (Free: 100 CU-hours and 1 GB per project) | ≈ $20 (Launch, $0.106 per CU-hour; about 180 CU-hours with the database awake all day) | ≈ $40–80 (0.5–1 CU all day) + storage $0.35/GB |
| **Maps** | $0 (OpenStreetMap tiles, light use) | $0, but OSM's tile policy discourages heavy use: move to OpenFreeMap (free) or a paid tile host | needs a tile provider: OpenFreeMap (free, no SLA) or a paid one |
| **Other services** (NYC Open Data, DSNY ArcGIS, GeoSearch, Open Food Facts) | $0 | $0 | $0, with server caching to stay inside their fair-use limits |
| **Total, paid AI** | **≈ $22** | **≈ $180–200** | **≈ $1,600–1,700** |
| **Total, free AI** | **$0–7** | n/a | n/a |

The AI is the cost that grows. At every size it is 80–90% of the bill.

## Things that would change these numbers

- **Free vs paid Gemini is also a privacy decision**, not only a cost one: on the free tier Google
  may use and human-review what's sent (see `docs/security-audit-2.0.md`).
- **Batch or cached-prompt pricing**: Google lists lower batch prices for Flash-Lite (about half),
  and context caching could cut the repeated 1,250-token rules prompt. Neither is wired up.
- **Fewer image tokens**: a smaller upload (e.g. 768 px) would cut image tokens, at some risk to
  accuracy. Measure with the 200-scenario set before changing it.
- **Real usage data**: replace the per-user assumptions after a few weeks of real traffic. The
  `/api/health` endpoint already reports AI calls used today.

## Performance notes

- Live checks (11 Dec): rules-answered assistant questions 0.13–0.32 s; barcode lookup 0.12 s
  (cached); a real photo-free AI scan took 9.5 s right after Gemini returned 503 errors on the
  first route. Scan latency with a healthy route still needs a clean measurement (it can only be
  done with the live key, so on the deployed site).
- Render Free sleeps after 15 minutes idle, so the first request after a quiet period takes about 50 s.
  The service worker hides this for the app shell and guide, but not for scans.

Sources: Google's Gemini 3.1 Flash-Lite announcement and Gemini API pricing page; Render pricing
page; Neon pricing and plan docs (Free: 100 CU-hours and 1 GB per project; Launch: $0.106 per
CU-hour, $0.35/GB-month).
