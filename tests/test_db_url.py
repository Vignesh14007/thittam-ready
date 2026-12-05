"""Deploy: a Neon URL pasted as-is must work, and the website must start even if the database is down."""
import logging

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import session as db_session
from app.db.session import _engine_options, normalise_db_url

NEON = "ep-cool-name-a1b2c3d4.ap-southeast-1.aws.neon.tech"  # fake host, Singapore region style


@pytest.mark.parametrize("given, expected", [
    (f"postgresql://u:p@{NEON}/neondb?sslmode=require&channel_binding=require",
     f"postgresql+psycopg://u:p@{NEON}/neondb?sslmode=require&channel_binding=require"),
    (f"postgres://u:p@{NEON}/neondb?sslmode=require", f"postgresql+psycopg://u:p@{NEON}/neondb?sslmode=require"),
    (f"postgresql://u:p@{NEON}/neondb", f"postgresql+psycopg://u:p@{NEON}/neondb?sslmode=require"),  # added
    ("postgresql+psycopg://thittam:thittam@localhost:5433/thittam",
     "postgresql+psycopg://thittam:thittam@localhost:5433/thittam"),  # local: untouched, no SSL forced
    ("sqlite+pysqlite:///:memory:", "sqlite+pysqlite:///:memory:"),
])
def test_normalise_db_url(given, expected):
    assert normalise_db_url(given) == expected


def test_password_with_special_characters_survives():
    url = normalise_db_url(f"postgresql://u:p%40ss%2Fw@{NEON}/neondb")
    assert "p%40ss%2Fw@" in url


def test_engine_options_small_pool_for_postgres_only():
    assert _engine_options("sqlite+pysqlite:///:memory:") == {}
    opts = _engine_options(f"postgresql+psycopg://u:p@{NEON}/neondb?sslmode=require")
    assert opts["pool_size"] + opts["max_overflow"] <= 4 and opts["pool_recycle"] <= 300


def test_website_starts_when_database_is_down(monkeypatch, caplog):
    def down():
        raise ConnectionError("db asleep")
    monkeypatch.setattr(db_session, "init_db", down)
    with caplog.at_level(logging.WARNING), TestClient(main.app) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/").status_code == 200
    assert "ConnectionError" in caplog.text and "db asleep" not in caplog.text  # no error text (could hold URL)
