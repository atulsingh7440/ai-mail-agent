import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.db.database import engine, Base
from app.models import User, Label, Email, Subscription  # noqa: F401
from app.routes.auth import router as auth_router
from app.routes.emails import router as emails_router
from app.routes.replies import router as replies_router
from app.routes.subscriptions import router as subscriptions_router
from app.services.telegram_bot import create_bot_application
from app.services.polling_service import polling_loop
from app.routes.voice import router as voice_router
import asyncio
import uvicorn
# WHY store bot globally?
# We need to access it in lifespan (start/stop).
telegram_bot = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global telegram_bot

    # --- SERVER STARTING ---
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Database tables created/verified")

    # Start Telegram bot
    try:
        telegram_bot = create_bot_application()
        await telegram_bot.initialize()
        await telegram_bot.start()
        await telegram_bot.updater.start_polling()
        print("Telegram bot started")
    except Exception as e:
        print(f"Telegram bot failed to start: {e}")
        telegram_bot = None

    # Start background polling loop
    # WHY asyncio.create_task?
    # Runs the polling loop in the background.
    # FastAPI server continues handling requests normally.
    # The task lives as long as the server lives.
    poll_task = asyncio.create_task(polling_loop())
    print("Email polling loop started")

    yield

    # --- SERVER STOPPING ---
    poll_task.cancel()
    print("Polling loop stopped")

    if telegram_bot:
        await telegram_bot.updater.stop()
        await telegram_bot.stop()
        await telegram_bot.shutdown()
        print("Telegram bot stopped")

    await engine.dispose()
    print("Database connection closed")


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered Gmail assistant",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "chrome-extension://*",
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:8000",
    "https://mail.google.com"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route modules
app.include_router(auth_router)
app.include_router(emails_router)
app.include_router(replies_router)
app.include_router(subscriptions_router)
app.include_router(voice_router)


@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "status": "running",
        "version": "0.1.0",
        "telegram_bot": "active" if telegram_bot else "inactive",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}

from fastapi import Request

@app.post("/log")
async def extension_log(request: Request):
    data = await request.json()
    msg = data.get('msg', '')
    
    # Print to terminal
    print(f"\n[BROWSER EXTENSION LOG]: {msg}\n")
    
    # Write to file so the AI can read it!
    with open("extension_logs.txt", "a", encoding="utf-8") as f:
        f.write(msg + "\n")
        
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
