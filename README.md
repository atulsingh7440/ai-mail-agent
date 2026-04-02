# 🤖 AI Mail Agent

> AI-powered Gmail assistant that auto-classifies emails, generates smart replies, and sends real-time notifications — all running 24/7.

---

## 🎯 What It Does

Email arrives → AI reads it → Classifies into dynamic labels → Applies label in Gmail → Generates reply draft → Notifies you on Telegram → You approve/modify/voice-reply → Gmail sends it.

**You never open Gmail to sort emails again.**

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────┐
│              CLOUD SERVER (24/7)                    │
│                                                     │
│  FastAPI Backend                                    │
│  ├── Gmail API (fetch, label, send)                │
│  ├── Groq AI (classify, reply, voice)              │
│  ├── PostgreSQL (store everything)                  │
│  ├── Telegram Bot (notifications + actions)        │
│  └── Polling Loop (checks every 60s)               │
└──────┬──────────────────────┬──────────────────────┘
       │                      │
  ┌────▼─────┐         ┌─────▼──────────┐
  │ Telegram  │         │ Chrome         │
  │ Bot       │         │ Extension      │
  │           │         │                │
  │ Notify    │         │ Dashboard      │
  │ Reply     │         │ Reply          │
  │ Voice     │         │ Voice          │
  └───────────┘         └────────────────┘
```

---

## ✨ Features

### 📧 Smart Email Classification
- AI dynamically creates contextual labels (not just fixed categories)
- Interview-specific labels: Schedule, HR Communication, Offer, Assessment, Rejection
- Custom labels for unique emails: "Product Launch", "Travel Booking", etc.

### ✉️ AI Reply Generation
- Context-aware professional replies
- Tone adapts to email type (formal for recruiters, casual for colleagues)
- Modify reply via text instruction or voice

### 🎙️ Multilingual Voice Input
- Speak in Hindi, English, or 90+ languages
- Whisper transcribes → AI generates English reply
- Works on Telegram (native) and Chrome Extension

### 📱 Telegram Notifications
- Instant notifications for subscribed labels
- Inline buttons: Send / Modify / Voice / Ignore
- Works 24/7 even when laptop is closed

### 🌐 Chrome Extension Dashboard
- Glassmorphism UI with animated backgrounds
- 3 tabs: Inbox, Labels, Stats
- Reply + Voice modify directly from popup
- Badge shows pending email count

### 🏷️ Subscription System
- Subscribe only to labels you care about
- Interview Schedule → notify me instantly
- Marketing → store silently, no notification

### 🔄 24/7 Background Processing
- Polling loop checks Gmail every 60 seconds
- Skips already-classified emails (saves API calls)
- Auto-labels Gmail inbox

---

## 🛠️ Tech Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| Backend | **FastAPI** (Python) | Async, auto-docs, production-grade |
| AI Classification | **Llama 3.3 70B** (Groq) | Fast, free, accurate |
| AI Replies | **Llama 3.3 70B** (Groq) | Context-aware generation |
| Voice | **Whisper Large V3** (Groq) | 90+ languages, free |
| Database | **PostgreSQL** | Production standard, pgvector ready |
| ORM | **SQLAlchemy** (async) | Non-blocking DB operations |
| Auth | **Google OAuth 2.0** | Industry standard |
| Gmail | **Gmail API** | Fetch, label, send |
| Notifications | **Telegram Bot API** | Free, instant, voice support |
| Extension | **Chrome MV3** | Latest standard, vanilla JS |
| Deployment | **Render** + **Supabase** | Free tier, auto-deploy |

---

## 📁 Project Structure

```
ai-mail-agent/
│
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI entry + lifespan
│   │   ├── core/
│   │   │   └── config.py           # Environment config
│   │   ├── db/
│   │   │   └── database.py         # Async PostgreSQL connection
│   │   ├── models/
│   │   │   ├── user.py             # User + tokens
│   │   │   ├── email.py            # Classified emails
│   │   │   ├── label.py            # Dynamic labels
│   │   │   └── subscription.py     # Notification preferences
│   │   ├── routes/
│   │   │   ├── auth.py             # Google OAuth endpoints
│   │   │   ├── emails.py           # Classify + dashboard
│   │   │   ├── replies.py          # Generate + modify + send
│   │   │   ├── subscriptions.py    # Label subscriptions
│   │   │   └── voice.py            # Voice transcribe + reply
│   │   ├── services/
│   │   │   ├── gmail_service.py    # Gmail API operations
│   │   │   ├── telegram_service.py # Send notifications
│   │   │   ├── telegram_bot.py     # Bot commands + handlers
│   │   │   ├── whisper_service.py  # Audio transcription
│   │   │   ├── storage_service.py  # Database operations
│   │   │   └── polling_service.py  # Background email polling
│   │   └── agents/
│   │       ├── classifier.py       # AI classification
│   │       └── reply_generator.py  # AI reply generation
│   ├── requirements.txt
│   └── .env.example
│
├── extension/
│   ├── manifest.json
│   ├── popup.html
│   ├── popup.js
│   ├── styles.css
│   ├── voice.html
│   ├── voice.js
│   ├── background.js
│   └── icons/
│
└── README.md
```

---

## 🚀 Setup

### Prerequisites
- Python 3.12+
- PostgreSQL 17+
- Google Cloud Console account
- Groq API key (free)
- Telegram account

### 1. Clone & Install

```bash
git clone https://github.com/YOUR_USERNAME/ai-mail-agent.git
cd ai-mail-agent/backend

python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Mac/Linux

pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your actual API keys
```

### 3. Set Up PostgreSQL

```sql
CREATE DATABASE ai_mail_agent;
CREATE USER mailbot WITH PASSWORD 'mailbot123';
GRANT ALL PRIVILEGES ON DATABASE ai_mail_agent TO mailbot;
\c ai_mail_agent
GRANT ALL ON SCHEMA public TO mailbot;
```

### 4. Google Cloud Setup

1. Create project at [console.cloud.google.com](https://console.cloud.google.com)
2. Enable **Gmail API**
3. Configure **OAuth consent screen** (External)
4. Add scopes: `gmail.readonly`, `gmail.modify`, `gmail.labels`, `userinfo.email`, `userinfo.profile`
5. Create **OAuth 2.0 Client** (Web application)
6. Add redirect URI: `http://localhost:8000/auth/google/callback`
7. Copy Client ID & Secret to `.env`

### 5. Groq API Key

1. Sign up at [console.groq.com](https://console.groq.com)
2. Create API key → copy to `.env`

### 6. Telegram Bot

1. Open Telegram → search **@BotFather**
2. Send `/newbot` → follow steps
3. Copy token to `.env`

### 7. Run

```bash
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000/docs` → Swagger API documentation

### 8. Load Chrome Extension

1. Open `chrome://extensions/`
2. Enable **Developer mode**
3. Click **Load unpacked** → select `extension/` folder

---

## 📊 How Classification Works

```
Email arrives
    ↓
AI reads sender + subject + body
    ↓
Checks common labels (Interview Schedule, HR, Finance...)
    ↓
Fits a common label? → Use it
Doesn't fit? → Create a custom label ("Travel Booking", "Client Feedback")
    ↓
Apply label in Gmail (AI/Interview Schedule)
    ↓
Save to database
    ↓
Is label subscribed?
├── NO  → Stored silently
└── YES → Generate reply draft → Notify via Telegram
```

---

## 🎙️ Voice Reply Flow

```
User speaks (any language)
    ↓
Groq Whisper transcribes
    ↓
Transcript used as instruction to LLM
    ↓
LLM generates contextual English reply
    ↓
User previews → Send / Re-record
```

---

## 💰 Cost

| Service | Cost |
|---------|------|
| Groq (Llama + Whisper) | Free (14,400 req/day) |
| Supabase (PostgreSQL) | Free (500MB) |
| Render (Backend) | Free tier |
| Telegram Bot | Free |
| Chrome Web Store | ₹420 one-time |
| **Total** | **₹0 - ₹420** |

---

## 🔮 Future Roadmap

- [ ] Gmail Pub/Sub webhooks (real-time, replace polling)
- [ ] RAG with pgvector (personalized replies from past emails)
- [ ] Confidence-based routing (auto/review/uncertain)
- [ ] Analytics dashboard
- [ ] WhatsApp integration

---

## 👨‍💻 Author

**Atul Singh**

Built as a portfolio project demonstrating full-stack AI product development.

---

## 📝 License

MIT License — feel free to fork and build on it.#   a i - m a i l - a g e n t  
 