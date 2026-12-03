"""Simulates Telegram button clicks without a real bot."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import telegram_handler as bot
from app.db import users
from app.privacy.consent import hash_telegram_id

TG_ID = 555


@pytest.fixture(autouse=True)
def use_test_db(monkeypatch, session_factory):
    monkeypatch.setattr(bot, "SessionLocal", session_factory)


def _message_update():
    msg = SimpleNamespace(reply_text=AsyncMock())
    return SimpleNamespace(effective_user=SimpleNamespace(id=TG_ID), message=msg), msg


def _click(data):
    query = SimpleNamespace(data=data, answer=AsyncMock(), edit_message_text=AsyncMock())
    return SimpleNamespace(effective_user=SimpleNamespace(id=TG_ID), callback_query=query), query


def _user(session_factory):
    with session_factory() as db:
        return users.get_user(db, hash_telegram_id(TG_ID, "test-salt"))


async def test_full_onboarding(session_factory):
    upd, msg = _message_update()
    await bot.start(upd, None)
    msg.reply_text.assert_awaited_once()

    upd, q = _click("lang:ta")
    await bot.on_button(upd, None)
    assert "தனியுரிமை" in q.edit_message_text.call_args.args[0]

    upd, q = _click("consent:yes")
    await bot.on_button(upd, None)

    upd, q = _click("age:yes")
    await bot.on_button(upd, None)

    user = _user(session_factory)
    assert user.is_onboarded and user.language == "ta"


async def test_disagree_saves_nothing(session_factory):
    upd, _ = _message_update()
    await bot.start(upd, None)
    upd, _ = _click("lang:en")
    await bot.on_button(upd, None)
    upd, _ = _click("consent:no")
    await bot.on_button(upd, None)
    assert _user(session_factory) is None


async def test_under_18_saves_nothing(session_factory):
    upd, _ = _message_update()
    await bot.start(upd, None)
    for data in ("lang:en", "consent:yes", "age:no"):
        upd, _ = _click(data)
        await bot.on_button(upd, None)
    assert _user(session_factory) is None


async def test_check_blocked_before_onboarding():
    upd, msg = _message_update()
    await bot.check_cmd(upd, None)
    assert "/start" in msg.reply_text.call_args.args[0]


async def test_delete_flow(session_factory):
    upd, _ = _message_update()
    await bot.start(upd, None)
    upd, _ = _click("del:yes")
    await bot.on_button(upd, None)
    assert _user(session_factory) is None
