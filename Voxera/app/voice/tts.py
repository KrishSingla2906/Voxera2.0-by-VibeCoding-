"""Async Text-to-Speech generator using edge-tts."""

import io
import re
import edge_tts

from app.config import settings


def clean_text_for_speech(text: str) -> str:
    """Strip markdown, URLs, and media paths so spoken output sounds natural."""
    cleaned = re.sub(r"/media/images/\S+", "", text)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = re.sub(r"```[\s\S]*?```", "Code snippet is displayed on your screen.", cleaned)
    cleaned = re.sub(r"[*_`#>]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if len(cleaned) > 420:
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        preview = " ".join(sentences[:2]).strip()
        if preview:
            return f"{preview} The complete details are on your screen."
    return cleaned


async def synthesize_speech(text: str) -> bytes:
    """Convert text into MP3 audio bytes asynchronously using edge-tts."""
    spoken = clean_text_for_speech(text)
    if not spoken:
        return b""

    communicate = edge_tts.Communicate(
        spoken,
        voice=settings.assistant_voice,
        pitch="+4Hz",
        rate="+4%",
    )
    buffer = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buffer.write(chunk["data"])
    return buffer.getvalue()
