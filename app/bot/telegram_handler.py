"""Telegram bot: onboarding (language -> consent -> age), /lang, /delete, /check, /help.

Flow:
    /start -> choose language -> privacy notice -> agree? -> 18+? -> ready
"""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config import get_settings
from app.db import users
from app.db.session import SessionLocal
from app.privacy.consent import CONSENT_VERSION, hash_telegram_id, t

MD = ParseMode.MARKDOWN


def _id_hash(update: Update) -> str:
    return hash_telegram_id(update.effective_user.id, get_settings().secret_salt)


def _lang_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("English", callback_data="lang:en"),
          InlineKeyboardButton("தமிழ்", callback_data="lang:ta")]]
    )


def _two_buttons(lang: str, yes_key: str, no_key: str, prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(t(lang, yes_key), callback_data=f"{prefix}:yes"),
          InlineKeyboardButton(t(lang, no_key), callback_data=f"{prefix}:no")]]
    )


# ---------- commands ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    with SessionLocal() as db:
        user = users.get_or_create_user(db, _id_hash(update))
        lang = user.language
    await update.message.reply_text(t(lang, "welcome"), parse_mode=MD, reply_markup=_lang_keyboard())


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Choose language / மொழியைத் தேர்ந்தெடுக்கவும்:", reply_markup=_lang_keyboard())


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    with SessionLocal() as db:
        user = users.get_user(db, _id_hash(update))
    lang = user.language if user else "en"
    await update.message.reply_text(t(lang, "ready"))


async def check_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    with SessionLocal() as db:
        user = users.get_user(db, _id_hash(update))
    if not user or not user.is_onboarded:
        await update.message.reply_text(t(user.language if user else "en", "need_onboarding"))
        return
    await update.message.reply_text(t(user.language, "check_soon"))


async def delete_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    with SessionLocal() as db:
        user = users.get_user(db, _id_hash(update))
    if not user:
        await update.message.reply_text(t("en", "nothing_to_delete"))
        return
    await update.message.reply_text(
        t(user.language, "delete_confirm"),
        reply_markup=_two_buttons(user.language, "btn_delete_yes", "btn_delete_no", "del"),
    )


# ---------- button clicks ----------

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    kind, value = query.data.split(":", 1)
    settings = get_settings()

    with SessionLocal() as db:
        user = users.get_user(db, _id_hash(update))
        if user is None:  # e.g. clicked an old button after /delete
            await query.edit_message_text(t("en", "need_onboarding"))
            return

        if kind == "lang":
            users.set_language(db, user, value)
            lang = user.language
            if user.is_onboarded:
                await query.edit_message_text(t(lang, "lang_set"))
            else:
                await query.edit_message_text(
                    t(lang, "consent", version=CONSENT_VERSION, days=settings.data_retention_days),
                    parse_mode=MD,
                    reply_markup=_two_buttons(lang, "btn_agree", "btn_disagree", "consent"),
                )

        elif kind == "consent":
            lang = user.language
            if value == "yes":
                users.record_consent(db, user)
                await query.edit_message_text(
                    t(lang, "age"), parse_mode=MD,
                    reply_markup=_two_buttons(lang, "btn_yes", "btn_no", "age"),
                )
            else:
                users.delete_user(db, user)  # no consent -> keep nothing
                await query.edit_message_text(t(lang, "consent_no"))

        elif kind == "age":
            lang = user.language
            if value == "yes":
                users.confirm_age(db, user)
                await query.edit_message_text(t(lang, "ready"))
            else:
                users.delete_user(db, user)  # under 18 -> keep nothing (DPDP Sec. 9)
                await query.edit_message_text(t(lang, "age_no"))

        elif kind == "del":
            lang = user.language
            if value == "yes":
                users.delete_user(db, user)
                await query.edit_message_text(t(lang, "deleted"))
            else:
                await query.edit_message_text(t(lang, "delete_cancel"))


# ---------- other messages ----------

async def on_photo_or_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Week 1: we do NOT download files yet. Real processing starts in Week 2-3."""
    with SessionLocal() as db:
        user = users.get_user(db, _id_hash(update))
    if not user or not user.is_onboarded:
        await update.message.reply_text(t(user.language if user else "en", "need_onboarding"))
        return
    await update.message.reply_text(t(user.language, "check_soon"))


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    with SessionLocal() as db:
        user = users.get_user(db, _id_hash(update))
    await update.message.reply_text(t(user.language if user else "en", "unknown"))


def build_application() -> Application:
    token = get_settings().telegram_bot_token
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is not set. Add it to your .env file.")
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("check", check_cmd))
    app.add_handler(CommandHandler("delete", delete_cmd))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.ALL, on_photo_or_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    return app
