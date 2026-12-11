# BinWise 2.0 security and privacy audit

11 December 2026. Covers the code on `main` after the work-9 branch. Status words: **fixed** (changed
and covered by a test), **ok** (checked, nothing to change), **open** (known, not fixed, with the
reason).

| Area | Finding | Status |
|---|---|---|
| Password storage | scrypt (N=2^14, r=8, p=1, 64-byte key) with a random salt per user, constant-time compare; 8–128 characters | ok |
| Sessions | 256-bit random token in an `HttpOnly; SameSite=Lax` cookie, `Secure` over HTTPS; the database keeps only its SHA-256; 30-day expiry; sign-out deletes the row | ok (test: cookie flags) |
| Authorization | History, preferences, export, insights and team endpoints require a session; scans are filtered by the signed-in user's id, so one user can't read or delete another's | ok (tests: signed-out 401s, cross-user delete 404) |
| Account deletion | Deleted the user, but SQLite doesn't enforce `ON DELETE CASCADE`, so team membership could be left behind locally (Postgres in production did cascade) | **fixed**: preferences and membership are deleted explicitly |
| Rate limits | Per-IP limits keyed on the **first** `X-Forwarded-For` entry. Render appends to a client-supplied header instead of replacing it, so the first entry can be forged to dodge per-person limits | **fixed**: use Cloudflare's `CF-Connecting-IP` (set by Cloudflare, can't be forged), otherwise the entry Render's edge appended. The server-wide daily AI cap (1,000 calls) always applied, so cost was bounded |
| Excessive AI use | 10 scans and 15 questions per minute per person, a 1,000-call daily cap for the whole server (then honest demo answers), answer caching, rules-first assistant (no AI call for most item questions), barcode answers from the rules (no AI) | ok |
| Image uploads | Checked only that the string started with `data:image/` and its size, so an SVG or any bytes labelled as an image would be forwarded to the AI provider | **fixed**: only JPEG, PNG and WebP, and the file's first bytes must match its declared type; max ~6 MB (tests: SVG, fake PNG, bad base64, non-image URLs rejected) |
| Image metadata | The browser re-encodes every photo on a canvas before upload, which drops EXIF including GPS | ok (since 27c014b) |
| Photos stored? | Never written to the database or logs; history keeps only `had_photo: true` | ok (test: export contains no image data) |
| Locations in logs | Uvicorn's access log printed full URLs, including `lat`/`lng` and typed addresses in query strings, to Render's logs | **fixed**: a log filter removes query strings from access-log lines (test) |
| Location precision | Near me sent full GPS precision | **fixed**: rounded on the device to 3 decimals (~100 m) for nearby sites and 4 (~10 m) for the DSNY schedule, which needs the exact section |
| Input validation | Pydantic models with length limits on all text; preferences validated (NYC bounding box, list sizes, known site types and collection streams); team names cleaned | ok (tests) |
| Database | SQLAlchemy ORM with bound parameters only (no string-built SQL); Neon connection over TLS (`sslmode=require`, `channel_binding=require`); connection string only in Render's environment, never in the repository | ok |
| API keys | Gemini key only in Render's environment; `/api/health` shows the last 3 characters of the key so routes can be told apart | ok (test: no key prefixes in `/api/health`) |
| Content Security Policy | None | **fixed**: `default-src 'self'`; scripts only from self (Leaflet is self-hosted since Session C); images from self, data:, blob:, OpenStreetMap tiles; `connect-src 'self'`; `object-src 'none'`; `frame-ancestors 'none'`. `style-src` allows inline styles because bin colours are set in style attributes |
| Other headers | None | **fixed**: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` (camera, microphone, geolocation for this site only), `Cross-Origin-Opener-Policy: same-origin`, HSTS over HTTPS (test) |
| XSS | All user, AI and open-data text is passed through `escapeHtml` before `innerHTML`; links from data are escaped too | ok (reviewed the new Near me, favourites and impact code) |
| Third-party script integrity | Leaflet is loaded from cdnjs without a Subresource Integrity hash; the dev sandbox can't reach cdnjs to compute it | **fixed (Session C)**: Leaflet 1.9.4 is served from `/static/vendor` (copied from the npm package, whose registry checksum npm verifies); a test pins its SHA-256, and cdnjs is gone from the CSP |
| Dependencies | `pip-audit` runs in CI on every push (non-blocking); last run: no known vulnerabilities | ok |
| Service worker | Never caches `/api/` responses, so accounts and personal data aren't kept offline | ok (test) |
| AI provider retention | **Gemini free tier**: Google may use prompts, photos and responses to improve its products, human reviewers may read them, and Google asks developers not to send personal information. Its terms also bar apps directed to or likely used by under-18s, and require paid services for users in the EEA, UK and Switzerland | **open, needs Aditya**: the app and the privacy draft now say this plainly and ask people not to photograph anything personal. A paid tier (no product-improvement use) costs money, so it needs approval |
| Privacy promises | The About screen said photos "are never stored", which isn't true of the AI provider on the free tier | **fixed**: rewritten (BinWise never stores photos; Google may) |

## Privacy and terms drafts

- `docs/privacy-policy.md`
- `docs/terms-of-use.md`

Both are drafts for Aditya to review. They are not legal advice and are not yet linked as final policies.

## Tests

`tests/test_security.py` (headers, HSTS, upload validation, oversized upload, signed-out access,
cross-user delete, cookie flags, photos not saved, no key leak, log filtering, IP forging) plus the
existing auth, limits and account tests.
