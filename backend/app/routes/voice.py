from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db
from app.models.user import User
from app.models.email import Email
from app.models.label import Label
from app.services.whisper_service import transcribe_audio
from app.agents.reply_generator import generate_reply

router = APIRouter(prefix="/voice", tags=["Voice"])


@router.post("/transcribe")
async def transcribe_voice(
    audio: UploadFile = File(...),
):
    """
    WHY: Simple transcription endpoint.
    Upload audio → get text back.
    Can be used standalone or as part of reply flow.
    """
    audio_bytes = await audio.read()

    # WHY check file size?
    # Whisper has limits. Also prevents abuse.
    # 25MB is Groq's limit for audio files.
    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio file too large (max 25MB)")

    result = transcribe_audio(audio_bytes, filename=audio.filename or "audio.webm")

    if not result["success"]:
        raise HTTPException(status_code=500, detail=result.get("error", "Transcription failed"))

    return {
        "transcript": result["transcript"],
        "language": result.get("language", "unknown"),
    }


@router.post("/gmail-voice")
async def gmail_voice_reply(
    audio: UploadFile = File(...),
    sender: str = "",
    subject: str = "",
    body: str = "",
    current_reply: str = "",
    db: AsyncSession = Depends(get_db),
):
    """
    Gmail Extension voice endpoint.
    Records audio -> Whisper transcribes -> AI generates/modifies reply.
    No database email lookup needed - context comes from the extension.
    """
    audio_bytes = await audio.read()

    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio too large")

    # Step 1: Transcribe with Whisper
    whisper_result = transcribe_audio(audio_bytes, filename=audio.filename or "voice.webm")

    if not whisper_result["success"]:
        return {"reply": None, "transcript": "", "reason": "Transcription failed"}

    transcript = whisper_result["transcript"]
    if not transcript:
        return {"reply": None, "transcript": "", "reason": "No speech detected"}

    with open("backend_logs.txt", "a", encoding="utf-8") as f:
        f.write(f"\n--- GMAIL VOICE ---\nTranscript: {transcript}\nCurrent Reply: {current_reply[:100] if current_reply else 'EMPTY'}\n")

    # Step 2: Get user
    user_id = 1
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    # Step 3: Build instruction
    if current_reply.strip():
        instruction = f"EXISTING DRAFT: {current_reply}\n\nUSER INSTRUCTION: {transcript}"
    else:
        instruction = transcript

    # Step 4: Generate reply
    reply_result = generate_reply(
        sender=sender,
        subject=subject,
        body=body[:2000],
        user_name=user.name if user else "User",
        label="Personal",
        instruction=instruction,
    )

    with open("backend_logs.txt", "a", encoding="utf-8") as f:
        f.write(f"--- GMAIL VOICE RESULT ---\nReply: {reply_result.get('reply', 'None')[:100]}\n")

    return {
        "transcript": transcript,
        "reply": reply_result.get("reply"),
        "reason": reply_result.get("reason", ""),
        "action": "modified" if current_reply.strip() else "generated",
    }


@router.post("/reply/{email_id}")
async def voice_modify_reply(
    email_id: int,
    audio: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """
    WHY: Complete voice-to-reply flow.
    User records voice → transcribe → use as instruction →
    regenerate reply. One endpoint does everything.
    
    Flow:
    1. Receive audio file
    2. Transcribe with Whisper
    3. Use transcript as modification instruction
    4. Regenerate reply with AI
    5. Save new draft to database
    6. Return transcript + new reply
    """
    # Step 1: Read audio
    audio_bytes = await audio.read()

    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio too large")

    # Step 2: Transcribe
    whisper_result = transcribe_audio(audio_bytes, filename=audio.filename or "audio.webm")

    if not whisper_result["success"]:
        raise HTTPException(status_code=500, detail="Transcription failed")

    transcript = whisper_result["transcript"]

    if not transcript:
        raise HTTPException(status_code=400, detail="Could not understand audio")

    # Step 3: Get email from database
    result = await db.execute(select(Email).where(Email.id == email_id))
    email = result.scalar_one_or_none()

    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    # Get user
    result = await db.execute(select(User).where(User.id == email.user_id))
    user = result.scalar_one_or_none()

    # Get label
    result = await db.execute(select(Label).where(Label.id == email.ai_label_id))
    label = result.scalar_one_or_none()

    # Step 4: Regenerate reply using transcript as instruction
    reply_result = generate_reply(
        sender=email.sender,
        subject=email.subject,
        body=email.snippet,
        user_name=user.name if user else "User",
        label=label.name if label else "",
        instruction=transcript,
    )

    # Step 5: Save new draft
    if reply_result.get("reply"):
        email.reply_draft = reply_result["reply"]
        email.status = "modified"
        await db.commit()

    return {
        "email_id": email.id,
        "transcript": transcript,
        "language": whisper_result.get("language", "unknown"),
        "reply": reply_result.get("reply"),
        "needs_reply": reply_result.get("needs_reply", False),
    }