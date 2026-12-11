# BinWise 2.0: final report

11 December 2026 · https://binwise-r55r.onrender.com · repository `adityaya2507/binwise`

This report separates what is **done** (implemented, tested, deployed), **partial**, **simulated
only** (tested in desktop browsers or with mocked services), **needs real-world testing**, and
**blocked** (needs a person, money, credentials or data we don't have). Every figure in it comes
from a test run, a live check or a cited price page. Nothing is projected or invented.

## 1. Summary

BinWise now separates **what an item is** (the AI's job) from **where it goes** (33 verified NYC
rules, each with an official source and a check date). Around that core, 2.0 adds:

- a 268-item offline guide;
- barcode lookup;
- a rebuilt scanner;
- a grounded assistant;
- a quiz built on the rules;
- a map and pickup calendar with sources, update dates and DSNY holidays;
- an installable offline app;
- synced accounts with data export;
- an honest impact screen;
- campus mode with an aggregate-only institution dashboard;
- a security pass with privacy and terms drafts;
- cost estimates;
- a 213-scenario test set measured against the live AI.

The app still works with no account and, for the guide, with no network.

## 2. Status by phase

| # | Phase | Status | Key commits | Notes |
|---|---|---|---|---|
| 1 | Audit, baseline, CI | done | CI workflow | Baseline: 34 tests, no CI, AI both identified and chose bins, several answers contradicted DSNY |
| 2 | AI recognition | partial | 99da22c, b98558f, 27c014b | Category, soiling, AI certainty labels (no percentages), unknown → asks, correction picker, numbered boxes, EXIF stripped. **Real photos untested** (no licensed photo set) |
| 3 | Verified rules engine | done (admin screen: partial) | 99da22c | 33 rules, 11 official sources. Rules are updated through a pull request; CI checks every rule has a source and date. No web admin screen |
| 4 | Barcode | needs real-world test | 444ad5a | Open Food Facts (verified vs inferred), rules decide. Camera reading only where the browser has BarcodeDetector (Chrome/Edge Android); typed entry elsewhere. Live lookup confirmed (Coca-Cola can → blue bin) |
| 5 | Scan interface | needs real-world test | 27c014b | Live camera, review, crop, retake, cancel, error states. Tested with Chromium's fake camera |
| 6 | Guide and search | done | d154a72, 902d2c7 | 268 items, synonyms, typos, brands, material filter, 82 search regression tests, offline (service worker) |
| 7 | Disposal map | done (sources limited) | a87191b | NYC Open Data / DSNY sites with source and dataset update date, hours labelled "as listed" or "not listed", accepted materials from the verified rules, directions, NYC Transit Hub link. No verified dataset for stand-alone battery or donation-centre points beyond DSNY special-waste and textile sites |
| 8 | Collection calendar | done | a87191b | Next 4 weeks from DSNY's frequencies, DSNY's 13 recognised holidays marked (never moved), gaps reported, calendar file with holiday skips, 5 saved addresses |
| 9 | Campus mode | done (config) / blocked (content) | 013ac1d, 16d10fb | Institution config, NYU profile with residences, challenges, campaigns, QR codes, "not affiliated" notice. **No campus rules or locations**: none are verified, and NYU hasn't been asked |
| 10 | Impact | done | 177bc8d | Identified vs reported-disposed counted separately, lookups, learning, streaks. No tonnage or CO₂, with the reason explained |
| 11 | Quiz | partial | 8308d8f | Daily, levels, timed, mistakes review, achievements. Not done: image questions (no licensed photos), quiz team boards (needs server-side scoring) |
| 12 | Assistant | done | fbe17c9 | Rules first, NYC data for "where" and "when", AI only with rule citations |
| 13 | PWA | done (simulated) / needs real-world test | 8311631 | Manifest, icons, service worker (offline shell and guide), offline banner, tab restore, bottom navigation, safe areas. **iPhone/Android install untested** |
| 14 | Visual redesign | partial | 8311631 | One SVG icon set replaces emoji; green palette, light/dark and high contrast kept; bottom nav. Not a full screen-by-screen redesign |
| 15 | Accounts | done | f1911bb | Synced addresses, favourite sites, language, campus profile; data export; full deletion; everything works without an account |
| 16 | Security and privacy | done, with one open owner decision | afe92df | See `docs/security-audit-2.0.md`. **Open: Gemini free tier** lets Google use and human-review inputs (see §6) |
| 17 | Performance and costs | done | c1a29f1 | gzip, caching, rules-first; estimates in `docs/costs-and-performance-2.0.md` |
| 18 | Institutional dashboard | done (no real institution) | 013ac1d | Admins only via an environment variable; aggregates only; groups under 5 hidden; CSV; campaigns; QR; multi-institution by design |
| 19 | 213-scenario test set | done | b6ce927 + live run | Identification and rule accuracy measured separately (§4) |
| 20 | Delivery and documentation | done | this report | Screenshots, tests, architecture, APIs, costs, licences, limitations |

## 3. Tests

| Suite | Result | Where |
|---|---|---|
| Backend (pytest) | **see the last CI run (126 passed before the campus, danger-guard and scenario tests were added)** | `tests/*.py`, GitHub Actions on every push |
| Frontend unit (node:test) | **94 passed** (82 search, 7 quiz engine, 5 crop) | `tests/*.test.mjs` |
| Security regression | 12 tests (headers, uploads, auth boundaries, cookies, logs, IP forging, no photo storage) | `tests/test_security.py` |
| Dependency audit | `pip-audit`: no known vulnerabilities | CI |
| Browser checks (Playwright, mocked API) | Near me (sources, hours labels, holidays, calendar file), accounts (sync, favourites, export), offline reload with the guide still working, impact, campus dashboard, scan results/correction. No page errors | `scripts` used during development (not in CI) |
| Live checks on production | health; barcode; rules-answered questions in 0.1–0.3 s; NYC Open Data sites with dataset date; DSNY schedule with holidays; AI "not covered" fallback; map and tiles under the new CSP | Chrome, 11 Dec |
| Scenario set (live AI) | §4 | `tests/scenarios/scenarios.json`, `scripts/score_scenarios.py` |

Accessibility: keyboard tabs, focus states, live regions, high-contrast and readable-text modes
already existed and were kept. New controls have labels, 44 px touch targets and `aria-pressed`
states. No automated accessibility scanner (axe) could be installed in the sandbox, so none was run.

## 4. Scenario results (identification vs rules)

Scenarios run: 213 (HTTP errors: 0, demo answers: 0)

| Group | Runs | Identification | Rule (given the AI's category) | End-to-end bin |
|---|---|---|---|---|
| all | 213 | 94.8% | 100.0% | 97.2% |
| ambiguous | 2 | 100.0% | 100.0% | 100.0% |
| batteries | 3 | 100.0% | 100.0% | 100.0% |
| bulky | 2 | 100.0% | 100.0% | 100.0% |
| clean | 12 | 100.0% | 100.0% | 100.0% |
| contaminated | 7 | 100.0% | 100.0% | 100.0% |
| electronics | 4 | 100.0% | 100.0% | 100.0% |
| food | 4 | 100.0% | 100.0% | 100.0% |
| guide_item | 155 | 93.5% | 100.0% | 96.8% |
| hazardous | 5 | 100.0% | 100.0% | 100.0% |
| hygiene | 1 | 100.0% | 100.0% | 100.0% |
| incorrect_description | 3 | 66.7% | 100.0% | 66.7% |
| irrelevant | 2 | 100.0% | 100.0% | 100.0% |
| mixed_material | 7 | 100.0% | 100.0% | 100.0% |
| multiple_items | 2 | 100.0% | 100.0% | 100.0% |
| tanglers | 2 | 100.0% | 100.0% | 100.0% |
| textiles | 2 | 100.0% | 100.0% | 100.0% |

Latency per text scan: median 1.7 s, 95th percentile 14.1 s (includes cache hits for repeated texts).

Misses (identification or end-to-end):

| ID | Kind | Input | Expected | BinWise said |
|---|---|---|---|---|
| S052 | incorrect_description | plastic pizza box | cardboard, food_soiled_paper → GREEN_PAPER, BROWN_COMPOST | rigid_plastic → BLUE_RECYCLING |
| S104 | guide_item | cotton swabs and pads | hygiene → TRASH | small_trash_items → TRASH, small_trash_items → TRASH |
| S113 | guide_item | how do I throw away balloon | soft_plastic → TRASH | small_trash_items → TRASH |
| S125 | guide_item | can I recycle a medicine bottle? | glass_bottle_jar → BLUE_RECYCLING | rigid_plastic → BLUE_RECYCLING |
| S128 | guide_item | how do I throw away dental floss | hygiene → TRASH | small_trash_items → TRASH |
| S144 | guide_item | electric toothbrush | electronics → SPECIAL_DROPOFF | small_appliance → BLUE_RECYCLING, small_trash_items → TRASH |
| S158 | guide_item | how do I throw away chewing gum | small_trash_items → TRASH | food_scraps → BROWN_COMPOST |
| S174 | guide_item | bike | metal → BLUE_RECYCLING | small_appliance → BLUE_RECYCLING |
| S190 | guide_item | can I recycle a paper takeout box? | food_soiled_paper → BROWN_COMPOST | cardboard → GREEN_PAPER |
| S207 | guide_item | pizza box | food_soiled_paper → BROWN_COMPOST | cardboard → GREEN_PAPER |
| S209 | guide_item | nail polish | hazardous → SPECIAL_DROPOFF | glass_bottle_jar → BLUE_RECYCLING, rigid_plastic → BLUE_RECYCLING |

Run: 11 Dec 2026, live production, text descriptions only (`/api/classify`, nothing saved), Gemini
3.1 Flash-Lite with 3.6 Flash as the backup route. Raw results: `tests/scenarios/live-run-2026-12-11.json`.

**How to read this.** Identification asks whether the AI named an accepted category. Rule asks
whether, given that category, the rules engine gave the expected bin; it was 100% in every group.
End-to-end asks whether the bin the person sees is correct. When the input describes one item but
the AI also lists leftover food as its own item (for example "yogurt cup with a little yogurt left
in it" → plastic cup + food scraps), the expected item counts as found. That split matches DSNY's
advice to scrape food into compost. Scored strictly on the first item only, identification is 93.4%
and end-to-end 96.2%.

**What the misses show.**

- **Most misses still reach the right bin.** Cotton swabs, dental floss, a balloon and a medicine
  bottle were all given a neighbouring category that goes to the same bin.
- **Wrong bins (6 of 213):**
  - **nail polish → blue bin.** This was the one dangerous miss, now **fixed**: if the AI names a
    hazardous guide item but files it as glass or plastic, the item's verified rule wins (tested).
  - electric toothbrush → blue bin instead of an e-waste drop-off;
  - chewing gum → compost instead of trash;
  - "paper takeout box" and plain "pizza box" → green bin. The guide's answer assumes they're food-soiled.
    For plain "pizza box" either answer can be right, and the result card says how soiling changes it.
  - "plastic pizza box" (a misleading description) → blue bin, which goes with what the person said.
- **Latency:** most text scans took 1–4 s. The 95th percentile (14 s) comes from Gemini retries and
  the backup route, and from requests that arrived while the service was redeploying.
- **Not measured:** photo identification. The figures above are for typed descriptions only.


Rule accuracy in CI (given the correct category, does the engine reach the hand-written expected
bin?) is **100% over all 213 scenarios**. This was checked by `tests/test_scenarios.py`, which
covers every one of the 33 rules.

What the set does **not** cover yet:

- photos (blurry, irrelevant or multi-item), because there is no photo set we have the rights to;
- camera permission on real phones.

Outage, offline, invalid address, authentication and authorization cases are covered by automated
tests instead (provider failover tests, the service-worker offline browser check, geocode 404s, and
the auth and security tests).

## 5. Architecture

```
Phone/desktop browser (vanilla ES modules, service worker, localStorage)
   │  photo re-encoded on device (≤1024 px JPEG, no EXIF) · coordinates rounded
   ▼
FastAPI on Render (free) ── security headers, gzip, rate limits, daily AI cap
   ├─ /api/classify → AI identifies (Gemini 3.1 Flash-Lite → 3.6 Flash failover) → rules engine decides bin
   ├─ /api/ask      → rules / NYC data first → AI only with rule citations
   ├─ /api/barcode  → Open Food Facts (7-day cache) → rules engine
   ├─ /api/local/*  → NYC Open Data, DSNY ArcGIS, GeoSearch (cached) + DSNY holiday calendar
   ├─ /api/institutions/* → JSON profiles + aggregate dashboard (admins from env)
   └─ SQLAlchemy → Neon Postgres (users, sessions, scans, memberships, preferences, campaigns)
Rules: backend/data/nyc_rules.json → guide.json (build script, CI checks it's in sync)
```

## 6. Owner decisions and external blockers

1. **AI privacy and age terms (important).** BinWise uses Gemini's free tier. Under Google's current
   Gemini API terms (effective 23 Mar 2026), unpaid use lets Google use inputs to improve its products,
   human reviewers may read them, developers shouldn't send personal information, apps likely used by
   under-18s aren't allowed, and EEA/UK/Swiss users need paid services. The app now tells people
   this and asks them not to photograph anything personal. A paid tier (about $15/month at 100 daily
   users) changes this, but needs your approval.
2. **Privacy policy and terms**: drafts in `docs/`. They need your review and a contact email before
   publishing.
3. **Campus content**: no campus rules or locations are verified. NYU hasn't been contacted, and the
   profile says it isn't affiliated. To see the dashboard, set `INSTITUTION_ADMINS=nyu=<your email>`
   in Render.
4. **Real phones**: camera, barcode reading, install to home screen, and box positions on photos all
   need an iPhone and an Android phone.
5. **Old Render database**: it's unused since the move to Neon and expires about 30 days after creation.
   Delete it once you've confirmed nothing needs copying.
6. **Map tiles**: OpenStreetMap tiles are fine for light use. Move to OpenFreeMap or a tile host
   before heavy traffic.
7. **Straws**: still undecided. DSNY's pages don't list them, so there's no rule.

## 7. API inventory

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | /api/health | – | Status, AI routes, daily usage |
| POST | /api/classify | – (saves history if signed in) | Identify items (photo/text) → verified rules |
| POST | /api/decide | – | Re-decide after the person corrects the material (no AI) |
| GET | /api/rules | – | All verified rules with sources |
| POST | /api/ask | – | Grounded assistant |
| GET | /api/barcode/{code} | – | Open Food Facts lookup → rules |
| GET/POST | /api/stats | – | Anonymous community totals |
| GET | /api/local/geocode · /sites · /schedule · /calendar | – | NYC data: address lookup, nearest sites (+ source, update date, accepted materials), DSNY schedule, next 4 weeks with holidays |
| POST | /api/auth/signup · /login · /logout | – | Accounts |
| GET | /api/auth/me | – | Current user |
| GET/DELETE | /api/history, /api/history/{id} | user | Saved searches |
| GET/PUT | /api/account/prefs | user | Synced addresses, favourites, language, campus |
| GET | /api/account/export | user | Download all account data |
| DELETE | /api/account | user + password | Delete account and everything linked |
| GET/PUT/DELETE | /api/me/team, GET /api/teams, /api/leaderboard, /api/me/insights | user / – | Teams (totals only) and personal dashboard |
| GET | /api/institutions, /api/institutions/{id}, /{id}/qr.svg | – | Campus profiles, QR codes |
| GET | /api/institutions/{id}/dashboard, /report.csv | institution admin | Aggregate dashboard, CSV |
| POST/DELETE | /api/institutions/{id}/campaigns[/{cid}] | institution admin | Campaigns |
| GET | /sw.js, /manifest.webmanifest | – | Installable app |

External: Gemini API (free tier), Open Food Facts, NYC Open Data (Socrata), DSNY ArcGIS, NYC Planning
Labs GeoSearch, OpenStreetMap tiles, cdnjs (Leaflet), Neon, Render.

## 8. Licensing

| Data / code | Licence and requirement | How BinWise complies |
|---|---|---|
| Open Food Facts | Database: ODbL; credit and share-alike for derived databases | Credited in the app; packaging shown word for word as volunteer data; product data is cached for 7 days and not redistributed as a database |
| OpenStreetMap tiles | ODbL data, © OpenStreetMap contributors; tile usage policy (light use) | Attribution on the map; move to another tile host before heavy use |
| NYC Open Data / DSNY | NYC open data terms | Source named and linked next to every list |
| Leaflet | BSD-2-Clause | Loaded from cdnjs |
| segno | BSD-3-Clause | Python dependency |
| Icons | Drawn for BinWise | In `index.html` and `frontend/icons/` |
| Gemini API | Google APIs Terms + Gemini API Additional Terms | See §6 |

## 9. Screenshots

Before: `docs/screenshots/scan.png`, `guide.png`, `near-me.jpg`, `impact.png` (1.x).
After (phone width, mocked data where live data wasn't reachable from the test sandbox):
`2.0-scan-results.jpg`, `2.0-near.jpg`, `2.0-offline-guide.jpg` (offline, with bottom navigation),
`2.0-impact.jpg`, `2.0-campus.jpg`.

## 10. Rollback

Every change is its own commit on `main`, which Render deploys automatically. To roll back, use
Render → Deploys → Rollback, or `git revert <commit>` and push. New database tables (`preferences`,
`campaigns`) are only added, never altered, so an older version still runs against the same database.
