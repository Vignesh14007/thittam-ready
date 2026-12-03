"""FastAPI entry point.

BOT_MODE=polling  -> bot pulls messages from Telegram (local dev, no public URL needed)
BOT_MODE=webhook  -> Telegram pushes messages to /telegram/webhook (deployment)
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from telegram import Update

from app.bot.telegram_handler import build_application
from app.config import get_settings
from app.db.session import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    bot_app = build_application()
    app.state.bot = bot_app
    await bot_app.initialize()
    await bot_app.start()

    if settings.bot_mode == "webhook":
        await bot_app.bot.set_webhook(
            url=f"{settings.webhook_url}/telegram/webhook",
            secret_token=settings.webhook_secret or None,
        )
    else:
        await bot_app.bot.delete_webhook()
        await bot_app.updater.start_polling()

    yield

    if bot_app.updater and bot_app.updater.running:
        await bot_app.updater.stop()
    await bot_app.stop()
    await bot_app.shutdown()


app = FastAPI(title="Thittam Ready", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "mode": settings.bot_mode}


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict:
    # Reject requests that don't come from Telegram
    if settings.webhook_secret and x_telegram_bot_api_secret_token != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="Invalid secret")
    bot_app = request.app.state.bot
    update = Update.de_json(await request.json(), bot_app.bot)
    await bot_app.process_update(update)
    return {"ok": True}
