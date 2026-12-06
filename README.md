# ♻ BinWise — Snap it. Sort it. NYC rules, instantly.

Most New Yorkers want to sort their waste right, and most still get it wrong. A greasy pizza box in the
paper bin or a foam container in blue contaminates a whole load. NYC's rules are specific, change over time
(composting became mandatory citywide), and nobody reads the flyer.

**BinWise** uses an OpenAI vision model plus NYC Department of Sanitation (DSNY) rules to tell you exactly
which bin every item goes in, from a photo or a few typed words.

## Features
- 📷 **Photo sorting**: snap, upload, drag-and-drop or paste a photo. Images are resized in the browser before upload.
- 🧩 **Multi-item + part splitting**: one photo of a coffee cup becomes cup → trash, lid → blue, sleeve → green.
- 🗽 **NYC-specific rules**: blue / green / brown bins, trash, special drop-off (e-waste, batteries), donate/reuse.
- 🧼 **Prep steps + common mistakes** for every item, plus a confidence score that flags uncertain answers.
- 🤔 **Honest uncertainty**: blurry photo? It asks for a better one instead of guessing.
- 💬 **Ask mode + follow-ups**: "what if it's dirty?", "where do old laptops go?"
- 🌍 **10 languages** (English, Español, 中文, हिन्दी, Русский, বাংলা, Kreyòl, 한국어, Français, العربية), matching NYC's most common languages.
- 🔊 **Read aloud** for accessibility.
- 🎯 **Quiz mode**: "Which bin?" game to learn the rules.
- 🌱 **Impact tracker**: items sorted, items kept out of landfill, daily streak, quiz accuracy, history.
- 🏙 **Community counter**: totals across everyone using the server.
- 🛟 **Demo mode / auto-fallback**: if the API key is missing or the API fails, it serves offline answers so a live demo never dies.
- 🌙 Dark mode, mobile-first.

## Tech
- **Backend:** Python, FastAPI, OpenAI API (vision + Structured Outputs with a strict JSON schema)
- **Frontend:** vanilla HTML/CSS/JS, no build step
- **Rules:** `rules.py`, the NYC rules prompt and output schema

## Run it
```bash
git clone https://github.com/adityaya2507/binwise.git
cd binwise
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then put your OPENAI_API_KEY in .env
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```
Open http://localhost:8000. To use it on your phone, open `http://<your-laptop-ip>:8000` on the same Wi-Fi.
(The camera button still works as a file picker over plain HTTP. For a true live camera, deploy over HTTPS, e.g. Render.)

No key? It runs in **demo mode** with canned answers for common items.

## API
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/health` | – | demo mode flag, model, languages |
| POST | `/api/classify` | `{image?: dataURL, text?: string, language}` | items with bin, reason, prep steps, confidence |
| POST | `/api/ask` | `{question, context?, language}` | `{answer}` |
| GET/POST | `/api/stats` | `{bins: [...]}` | community totals |

## Roadmap
- Rules packs for other cities (and campus-specific bins)
- QR stickers on bins → opens BinWise for that location
- Dorm vs dorm leaderboards
- Building-manager dashboard showing which items are most often mis-sorted

Rules sources: [nyc.gov/recycle](https://www.nyc.gov/recycle), [nyc.gov/compost](https://www.nyc.gov/compost).
