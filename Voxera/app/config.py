"""Central configuration for Jarvis 3.0."""

from pathlib import Path
from pydantic import BaseModel
from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CONTENT_DIR = DATA_DIR / "content"
IMAGES_DIR = DATA_DIR / "images"
AUDIO_DIR = DATA_DIR / "audio"
DB_PATH = DATA_DIR / "jarvis_memory.db"
REMINDERS_PATH = DATA_DIR / "reminders.json"


class Settings(BaseModel):
    """Typed application settings loaded from `.env`."""

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_fast_model: str = "openai/gpt-oss-20b"
    assistant_name: str = "Jarvis"
    username: str = "User"
    assistant_voice: str = "en-CA-LiamNeural"
    huggingface_api_key: str = ""


def load_settings() -> Settings:
    """Load settings from `.env` and ensure runtime data directories exist."""
    for folder in (DATA_DIR, CONTENT_DIR, IMAGES_DIR, AUDIO_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    env = dotenv_values(BASE_DIR / ".env")
    return Settings(
        groq_api_key=env.get("GROQ_API_KEY", ""),
        groq_model=env.get("GROQ_MODEL", "openai/gpt-oss-120b"),
        groq_fast_model=env.get("GROQ_FAST_MODEL", "openai/gpt-oss-20b"),
        assistant_name=env.get("ASSISTANT_NAME", "Jarvis"),
        username=env.get("USERNAME", "User"),
        assistant_voice=env.get("ASSISTANT_VOICE", "en-CA-LiamNeural"),
        huggingface_api_key=env.get("HUGGINGFACE_API_KEY", ""),
    )


settings = load_settings()
