# BinWise 2.0: progress checklist

The assignment is in `docs/assignment-2.0.md`. This file is the hand-over between work sessions:
each session reads it first, works on its items, and updates it before ending (status, commit,
tests run, what is left).

Status words: **done** (implemented and tested), **needs physical test** (implemented, only
simulated or tested in a desktop browser), **partial**, **blocked** (needs credentials, money, data
or a person), **not started**.

## Standing rules (from Aditya)

- Commit only as `adityaya2507 <ab.mahajan25@gmail.com>`: `git -c user.name=adityaya2507 -c user.email=ab.mahajan25@gmail.com commit ...`. No co-author or session lines.
- **Render deploys every commit on `main` automatically** (render.yaml `autoDeployTrigger: commit`). So: pull and rebase, push to a fresh branch `work-N` (next unused number), wait for the GitHub "CI" workflow to pass, then fast-forward main: `git merge-base --is-ancestor origin/main HEAD && git push origin HEAD:main`. Never push main in the same command that waits on CI. Never push untested work to main.
- Verify on https://binwise-r55r.onrender.com after each deploy (`/api/health`).
- Never type passwords or API keys; never sign up for anything; free services only. No paid services, paid AI tiers or recurring costs without Aditya's approval. Never commit secrets.
- Never invent sanitation rules, confidence percentages, locations, opening hours, collection schedules or impact figures. Every disposal rule carries an official source and a verification date.
- Don't imply any partnership with NYU or any institution.
- Keep working features working; no placeholder screens or fake buttons.
- Don't mark anything done unless implemented and tested.

## Session plan (usage resets around 11:20 and 16:20)

- **Session A (11 Dec, 09:35):** audit + baseline, CI, the verified rules engine (Phase 3) and structured scan results (Phase 2 core).
- **Session B (scheduled 11:30):** guide expansion to hundreds of items + search (6), barcode scanning with Open Food Facts (4), scan interface (5), quiz on verified rules (11), grounded assistant (12).
- **Session C (scheduled 16:30):** map (7), collection calendar (8), campus mode + institutional dashboard (9, 18), impact (10), accounts (15), PWA (13), visual redesign (14), security/privacy (16), performance and costs (17), 200-scenario test set (19), final report (20).

Each session takes the next unfinished items if the previous one ran out of time.

## Checklist

| # | Item | Status | Notes |
|---|---|---|---|
| P1 | Audit, baseline measurements, CI | done | Baseline: 34 backend tests passing, no CI, no rules separation (the AI prompt both identified and chose bins), several answers contradicting current DSNY pages (paper cups, coffee pods, plastic cutlery, plastic bags). GitHub CI added (pytest, JS syntax, pip-audit: 0 known vulnerabilities). Now 47 tests. |
| P3 | Verified rules engine: structured rules with method, prep, exceptions, source, verification date; AI identifies only; admin rule updates | partial | `backend/data/nyc_rules.json` (33 rules, 11 official sources; checked 11 Dec 2026 against DSNY pages; medication, sharps, textiles and refrigerant appliances point to official guidance instead of instructions) + `backend/rules_engine.py`. The AI's own bin is ignored (kept as `ai_bin` for auditing). `/api/rules`, `/api/decide`. Admin updating: today by editing the JSON in a PR (CI checks every rule has a source and date); a web admin screen is still to do. Commit 99da22c, deployed. |
| P2 | AI recognition: multiple items, components, contamination, clarifying questions, corrections, honest uncertainty, image compression, no photo storage without consent | partial | Done: structured identification (category, soiling none/light/heavy, certainty clear/likely/unsure as the AI's own label, never a %), unknown material asks instead of guessing, material picker to correct any answer (no AI call). Photos are not stored today (only scan text/items for signed-in users who choose to save). Still to do: bounding boxes, blurry/irrelevant photo handling review, EXIF stripping check. |
| P6 | Waste guide: hundreds of items, synonyms, misspellings, natural language, offline, search regression tests | partial | Done (d154a72): 268 items in `scripts/guide_items.py` (item → rule category; run `python scripts/build_guide.py` after edits, CI checks the built `frontend/data/guide.json` is in sync); bins/steps/sources come only from the rules; offline copy in localStorage; search in `frontend/js/guide-search.js` (synonyms via aliases, typos, partial words, question stopwords, phrase ranking); recent + common searches; 67 search regression tests (`tests/guide_search.test.mjs`, run in CI). Still to do: brand/product names, category filters by material, a service worker so the guide works offline on a first visit too, translations of the 268 item names. |
| P4 | Barcode scanning (camera), Open Food Facts packaging, verified vs inferred, corrections | not started | Session B |
| P5 | Scan interface: preview, capture, crop, retake, barcode, voice, text, states, scan another | not started | Session B |
| P11 | Quiz: levels, daily, timed, image, misconceptions, mistake review, achievements, team boards | not started | Session B |
| P12 | Assistant grounded in rules + locations, sources, uncertainty, safe hazardous guidance | not started | Session B |
| P7 | Disposal map: verified locations, accepted materials, hours (verified vs unknown), filters, directions, Transit Hub link | not started | Session C |
| P8 | Collection calendar: address schedules, holidays, calendar export, reminders, saved addresses | not started | Session C |
| P9 | Campus mode (configurable, NYU profile without implying partnership), QR codes | not started | Session C |
| P10 | Impact: scanned vs reported disposed, documented methodology only | not started | Session C |
| P13 | PWA / mobile app shell, offline guide | not started | Session C |
| P14 | Visual redesign: green palette, icons not emoji, light/dark | not started | Session C |
| P15 | Accounts and personalization, export, deletion | not started | Session C |
| P16 | Security and privacy audit, AI provider retention check, privacy policy + terms drafts | not started | Session C |
| P17 | Performance and cost estimates (100 / 1k / 10k daily users) | not started | Session C |
| P18 | Institutional dashboard (aggregates only, multi-institution design) | not started | Session C |
| P19 | 200-scenario test set, identification vs rule accuracy measured separately | not started | Session C |
| P20 | Final report: screenshots, tests, architecture, API inventory, costs, licensing, limitations | not started | Session C |

## Log

- 11 Dec 09:35 (Session A): assignment saved, checklist created, CI workflow added.
- 11 Dec 10:10 (Session A): verified rules engine merged and deployed (99da22c); guide/quiz contradictions with DSNY fixed. Next session: build the expanded guide (P6) FROM the rules file so the guide, quiz, scan and assistant all share one source of truth.
- 11 Dec 10:20 (Session A): verified on production: /api/rules serves the 33 rules; a real Gemini scan ("greasy pizza box and an empty iced coffee cup with straw") went through the rules engine (pizza box → compost, cup → recycling). That scan took 9.5 s right after Gemini returned 503s on the first route; Session B should re-measure scan latency (the prompt is longer now) and decide straws explicitly (DSNY's pages don't list them).
- 11 Dec 10:55 (Session A, continued at Aditya's request): P6 guide rebuilt on the rules (268 items, search + 67 regression tests), merged and deployed (d154a72). The old `frontend/js/guide-data.js` is gone; the quiz still uses `QUIZ_ITEMS` in constants.js and should be rebuilt on the rules (P11). Session B: continue with P4 barcode, P5 scan interface, P11 quiz, P12 assistant, and the P6 leftovers above.
- 11 Dec 10:45 (Session A, Aditya's request): database moved to Neon (free project "binwise", AWS US West 2 / Oregon, direct connection, no pooling). Aditya pasted the connection string into Render's DATABASE_URL; render.yaml now has `sync: false` for it (b84ddac). Verified: the app created its 4 tables in Neon and the live deploy holds 10 connections there. The new database started empty: nothing was copied from Render's database (Aditya has not said whether it holds real accounts; copy them before deleting it if it does). The `binwise-db` block in render.yaml and the Render database itself are kept only as a fallback; delete both once Aditya confirms (Render's free database expires 30 days after creation anyway). Do not put the connection string in the repo.
