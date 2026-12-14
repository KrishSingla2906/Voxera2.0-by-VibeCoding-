"""Speech-to-Text engine powered by Groq Whisper (`whisper-large-v3-turbo`)."""

from groq import Groq

from app.config import settings


def transcribe_audio_bytes(audio_bytes: bytes, filename: str = "recording.webm") -> str:
    """Transcribe recorded browser audio bytes using Groq Whisper."""
    if not audio_bytes:
        return ""
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is missing in .env")

    client = Groq(api_key=settings.groq_api_key)
    transcription = client.audio.transcriptions.create(
        file=(filename, audio_bytes),
        model="whisper-large-v3-turbo",
        response_format="text",
    )
    return str(transcription).strip()
