## Project Structure

**Backend**
- `app/main.py` — FastAPI entry + lifespan
- `app/core/config.py` — Environment config
- `app/db/database.py` — Async PostgreSQL connection
- `app/models/` — user, email, label, subscription
- `app/routes/` — auth, emails, replies, subscriptions, voice
- `app/services/` — gmail, telegram, whisper, storage, polling
- `app/agents/` — classifier, reply_generator

**Extension**
- `manifest.json` — Chrome MV3 config
- `popup.html / popup.js` — Main dashboard UI
- `voice.html / voice.js` — Voice input page
- `background.js` — Service worker
