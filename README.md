# 🤖 AI Mail Agent

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-F55036?style=for-the-badge&logo=groq&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-316192?style=for-the-badge&logo=postgresql&logoColor=white)
![Chrome Extension](https://img.shields.io/badge/Chrome_Extension-4285F4?style=for-the-badge&logo=googlechrome&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)
![Status](https://img.shields.io/badge/Status-Live-brightgreen?style=for-the-badge)
![Cost](https://img.shields.io/badge/Cost-%E2%82%B90-gold?style=for-the-badge)

> **An AI-powered Gmail assistant that classifies emails, drafts replies, and sends Telegram notifications — running 24/7 on the cloud.**

---

## 🎯 The Problem It Solves

During interview prep, I was drowning in emails — recruiter outreach, scheduling, assessments, rejections — all mixed into one inbox with no way to triage fast.

**AI Mail Agent fixes this:**

```
Email arrives → AI classifies it → Gmail gets labeled → Draft reply generated → Telegram notifies you → You approve in one tap
```

**You never open Gmail to sort emails again.**

---

## ✨ Features

### 📧 Smart Classification
AI dynamically creates contextual labels — not hardcoded categories. Interview-specific labels pre-loaded:

`Interview Schedule` · `HR Communication` · `Recruiter Outreach` · `Job Application` · `Job Offer` · `Job Rejection` · `Assessment`

Custom labels for anything else: `"Travel Booking"`, `"Product Launch"`, `"Client Feedback"` — created on the fly.

### ✉️ AI Reply Generation
Context-aware professional replies that adapt tone automatically — formal for recruiters, casual for colleagues. Modify via **text instruction** or **voice**. Human-in-the-loop: you always approve before sending.

### 🎙️ Multilingual Voice Input
Speak in **Hindi, English, or 90+ languages** — Groq Whisper transcribes your instruction, LLM generates a clean English reply. Works natively on both **Telegram** and the **Chrome Extension**.

### 🔔 Telegram Notifications
Instant alerts for labels you subscribe to, with inline action buttons:

`✅ Send`  `✏️ Modify`  `🎙️ Voice`  `🚫 Ignore`

Works 24/7, even when your laptop is closed.

### 🌐 Chrome Extension Dashboard
Glassmorphism UI with animated backgrounds — **3 tabs: Inbox · Labels · Stats**. Reply and voice-modify directly from the popup. Badge counter shows pending emails at a glance.

### 🏷️ Subscription System
Control your noise level — subscribe only to what matters:
- `Interview Schedule` → notify instantly ✅
- `Marketing` → store silently, no ping ✅

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    CLOUD SERVER  (24/7)                      │
│                                                              │
│   FastAPI Backend                                            │
│   ├── Gmail API          fetch · label · send               │
│   ├── Groq AI            classify · reply · voice           │
│   ├── PostgreSQL         store everything                    │
│   ├── Telegram Bot       notify · action                    │
│   └── Polling Loop       checks every 60 seconds            │
└───────────────┬──────────────────────────┬───────────────────┘
                │                          │
        ┌───────▼──────┐          ┌────────▼──────────┐
        │  Telegram     │          │  Chrome Extension  │
        │  · Notify     │          │  · Dashboard       │
        │  · Reply      │          │  · Reply Modal     │
        │  · Voice      │          │  · Voice Input     │
        └───────────────┘          └────────────────────┘
```

### How Classification Works

```
Email arrives
      |
      v
AI reads sender + subject + body
      |
      v
Does it fit a known label?
   |             |
  YES            NO
   |             |
   v             v
Use it     Create custom label
   |             |
   +------+------+
          |
          v
  Apply label in Gmail (AI/ prefix)
          |
          v
    Save to database
          |
          v
  Is label subscribed?
      |         |
      NO        YES
      |          |
      v          v
  Store      Generate reply draft
 silently         |
                  v
        Notify via Telegram
```

---

## 🛠️ Tech Stack

| Layer | Technology | Reason |
|-------|-----------|--------|
| Backend | **FastAPI** (Python 3.12) | Async, auto-docs, production-grade |
| AI Classification | **Llama 3.3 70B** via Groq | Fast inference, free tier, accurate |
| AI Replies | **Llama 3.3 70B** via Groq | Context-aware generation |
| Voice | **Whisper Large V3** via Groq | 90+ languages, completely free |
| Database | **PostgreSQL** (Neon) | Production standard, pgvector-ready |
| ORM | **SQLAlchemy** (async) | Non-blocking DB operations |
| Auth | **Google OAuth 2.0** | Industry standard |
| Gmail | **Gmail API** | Fetch, label, send |
| Notifications | **Telegram Bot API** | Free, instant, voice-native |
| Extension | **Chrome MV3** | Latest Manifest V3 standard |
| Hosting | **GCP e2-micro VM** | Always Free tier, 24/7 uptime |
| Domain | **DuckDNS + Caddy** | Free HTTPS with auto-cert |

---



---

## 🚀 Getting Started

### Prerequisites

- Python 3.12+
- PostgreSQL 17+
- Google Cloud Console account
- [Groq API key](https://console.groq.com) — free
- Telegram account

### 1. Clone & Install

```bash
git clone https://github.com/YOUR_USERNAME/ai-mail-agent.git
cd ai-mail-agent/backend

python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Fill in your API keys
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
3. Configure **OAuth consent screen** — External
4. Add scopes: `gmail.readonly` · `gmail.modify` · `gmail.labels` · `userinfo.email` · `userinfo.profile`
5. Create **OAuth 2.0 Client ID** — Web application
6. Add redirect URI: `http://localhost:8000/auth/google/callback`
7. Copy **Client ID** and **Secret** to `.env`

### 5. Groq + Telegram

```bash
# Groq: sign up at console.groq.com → create API key → paste in .env
# Telegram: open @BotFather → /newbot → follow steps → copy token → paste in .env
```

### 6. Run

```bash
uvicorn app.main:app --reload --port 8000
```

Open [http://localhost:8000/docs](http://localhost:8000/docs) for the Swagger API explorer.

### 7. Load Chrome Extension

1. Open `chrome://extensions/`
2. Enable **Developer mode** (top-right toggle)
3. Click **Load unpacked** — select the `extension/` folder

---

## 🎙️ Voice Reply Flow

```
You speak in any language
          |
          v
Groq Whisper transcribes audio
          |
          v
Transcript used as instruction to LLM
          |
          v
LLM generates contextual English reply
          |
          v
Preview  -->  Send  or  Re-record
```

---

## 💰 Running Cost

| Service | Plan | Cost |
|---------|------|------|
| Groq (Llama 3.3 70B + Whisper) | Free tier — 14,400 req/day | **Rs. 0** |
| Neon PostgreSQL | Free tier — 500MB | **Rs. 0** |
| GCP e2-micro VM | Always Free tier | **Rs. 0** |
| DuckDNS domain | Free | **Rs. 0** |
| Telegram Bot | Free | **Rs. 0** |
| Chrome Web Store *(optional)* | One-time | **Rs. 420** |
| **Total** | | **Rs. 0 – Rs. 420** |

---

## 🧠 Key Design Decisions

| Decision | Why |
|----------|-----|
| **GCP VM over Cloud Run** | Cloud Run scales to zero — breaks the persistent polling loop |
| **DuckDNS over raw IP** | Google OAuth blocks raw IPs as redirect URIs |
| **Human-in-the-loop** | All replies require user approval — no automated sends |
| **Groq over OpenAI** | Faster inference + completely free for this scale |
| **Polling over webhooks** | Simpler to build reliably; Pub/Sub webhooks deferred to roadmap |

---

## 🔮 Roadmap

- [ ] **Gmail Pub/Sub webhooks** — replace polling with real-time push notifications
- [ ] **RAG with pgvector** — personalized replies trained on your past email style
- [ ] **Analytics dashboard** — email trends, label distribution, response rates
- [ ] **WhatsApp integration** — notifications via WhatsApp Business API
- [ ] **Chrome Web Store** — public release

---

## 👨‍💻 Author

**Atul Singh** — AI Engineer at Jio Games

Built as a portfolio project demonstrating end-to-end AI product development — from OAuth flows and async backends to Chrome extensions and Telegram bots.

[![GitHub](https://img.shields.io/badge/GitHub-100000?style=for-the-badge&logo=github&logoColor=white)](https://github.com/YOUR_USERNAME)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-0077B5?style=for-the-badge&logo=linkedin&logoColor=white)](https://linkedin.com/in/YOUR_PROFILE)

---

## 📝 License

MIT License — fork it, build on it, make it yours.

---

*Built to solve a real problem · 100% free to run · production-deployed*
