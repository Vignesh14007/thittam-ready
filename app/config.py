"""All settings come from environment variables (.env). Never hard-code secrets."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Telegram is an extra channel for later (v2). Off by default; the website is the main channel.
    enable_telegram: bool = False
    telegram_bot_token: str = ""
    secret_salt: str = ""
    database_url: str = "postgresql+psycopg://thittam:thittam@localhost:5432/thittam"

    bot_mode: str = "polling"  # "polling" or "webhook"
    webhook_url: str = ""
    webhook_secret: str = ""

    data_retention_days: int = 30

    # Shown on the website footer + privacy page (DPDP grievance contact). Replace before launch.
    grievance_email: str = "grievance@example.com"

    # Cloud OCR fallback (Phase 2). OFF by default. Even when on, it never gets Aadhaar cards,
    # unknown documents or needs_review images: only masked community/income/marksheet images.
    enable_cloud_ocr: bool = False
    mistral_api_key: str = ""  # OCR fallback (masked, non-Aadhaar images only)

    # later weeks
    sarvam_api_key: str = ""  # Tamil OCR backup + voice
    gemini_api_key: str = ""  # explanations + embeddings; never personal data
    # Phase 4: free-tier model names (check https://ai.google.dev/gemini-api/docs/models if one is retired)
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embed_model: str = "gemini-embedding-001"
    groq_api_key: str = ""  # fallback LLM, text only


@lru_cache
def get_settings() -> Settings:
    return Settings()
