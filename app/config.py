"""All settings come from environment variables (.env). Never hard-code secrets."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    telegram_bot_token: str = ""
    secret_salt: str = ""
    database_url: str = "postgresql+psycopg://thittam:thittam@localhost:5432/thittam"

    bot_mode: str = "polling"  # "polling" or "webhook"
    webhook_url: str = ""
    webhook_secret: str = ""

    data_retention_days: int = 30

    # later weeks
    mistral_api_key: str = ""  # main OCR (masked images only)
    sarvam_api_key: str = ""  # Tamil OCR backup + voice
    gemini_api_key: str = ""  # explanations + embeddings; never personal data
    groq_api_key: str = ""  # fallback LLM, text only


@lru_cache
def get_settings() -> Settings:
    return Settings()
