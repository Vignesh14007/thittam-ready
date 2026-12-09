"""FastAPI entry point.

Main channel: the website (GET /, GET /privacy). "Check and forget": no login, nothing personal stored.

Telegram is optional (v2). It starts only if ENABLE_TELEGRAM=true AND TELEGRAM_BOT_TOKEN is set:
    BOT_MODE=polling  -> bot pulls messages from Telegram (local dev, no public URL needed)
    BOT_MODE=webhook  -> Telegram pushes messages to /telegram/webhook (deployment)
"""
import logging
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from telegram import Update

from app.bot.telegram_handler import build_application
from app.config import Settings, get_settings
from app.db.session import init_db, try_init_db
from app.schemes.catalog import all_schemes
from app.web.routes import router as web_router

settings = get_settings()
logger = logging.getLogger(__name__)


def telegram_enabled(s: Settings) -> bool:
    """The bot runs only when it is switched on AND has a token."""
    return s.enable_telegram and bool(s.telegram_bot_token)


async def _start_bot():
    bot_app = build_application()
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
    return bot_app


async def _stop_bot(bot_app) -> None:
    if bot_app.updater and bot_app.updater.running:
        await bot_app.updater.stop()
    await bot_app.stop()
    await bot_app.shutdown()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load + check every scheme file now: a broken file stops start-up with a clear error (file + field).
    logger.info("Scheme catalog: %d schemes loaded.", len(all_schemes()))
    app.state.bot = None
    if telegram_enabled(settings):
        init_db()  # the bot stores consent per user: it can't run without the database
        app.state.bot = await _start_bot()
    elif settings.enable_telegram:
        logger.warning("ENABLE_TELEGRAM=true but TELEGRAM_BOT_TOKEN is empty: Telegram bot not started.")
    else:
        logger.info("Telegram bot is off (ENABLE_TELEGRAM=false). Website only.")
    if app.state.bot is None:
        try_init_db()  # the website keeps working if the database is asleep or down

    yield

    if app.state.bot is not None:
        await _stop_bot(app.state.bot)


app = FastAPI(title="Thittam Ready", version="0.2.0", lifespan=lifespan)
app.include_router(web_router)
# Pre-built Tailwind CSS (scripts/build_css.sh): no CDN, works on slow networks.
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "web" / "static"), name="static")


@app.get("/health")
async def health(request: Request) -> dict:
    return {"status": "ok", "telegram": getattr(request.app.state, "bot", None) is not None}


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict:
    bot_app = getattr(request.app.state, "bot", None)
    if bot_app is None:  # Telegram is switched off
        raise HTTPException(status_code=404, detail="Telegram is not enabled")
    # Reject requests that don't come from Telegram
    if settings.webhook_secret and x_telegram_bot_api_secret_token != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="Invalid secret")
    update = Update.de_json(await request.json(), bot_app.bot)
    await bot_app.process_update(update)
    return {"ok": True}
