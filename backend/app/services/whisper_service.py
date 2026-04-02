import httpx
from app.core.config import settings

# WHY use Groq's Whisper?
# Same free tier as Llama — no extra API key needed.
# Whisper Large V3 Turbo — fast and accurate.
# Supports 90+ languages automatically (no language param needed).


def transcribe_audio(audio_bytes: bytes, filename: str = "audio.ogg") -> dict:
    """
    WHY: Takes audio bytes → sends to Groq Whisper → returns text.
    Called by both Telegram voice handler and Extension voice endpoint.
    
    WHY filename param?
    Groq needs to know the file format.
    Telegram sends .ogg, Extension sends .webm.
    Whisper handles both.
    """
    try:
        # WHY raw HTTP instead of groq library?
        # Groq Python library doesn't have great audio support yet.
        # Raw HTTP with multipart upload is more reliable.
        response = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={
                "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            },
            files={
                "file": (filename, audio_bytes, "audio/ogg"),
            },
            data={
                "model": "whisper-large-v3-turbo",
                # WHY no language param?
                # Whisper auto-detects the language.
                # User can speak Hindi, English, or mix — it handles all.
            },
            timeout=30.0
        )

        if response.status_code == 200:
            result = response.json()
            transcript = result.get("text", "").strip()
            return {
                "success": True,
                "transcript": transcript,
                "language": result.get("language", "unknown"),
            }
        else:
            return {
                "success": False,
                "transcript": "",
                "error": f"Whisper API error: {response.status_code} - {response.text}",
            }

    except Exception as e:
        print(f"Whisper transcription error: {e}")
        return {
            "success": False,
            "transcript": "",
            "error": str(e),
        }