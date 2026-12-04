import os

# Test settings: in-memory SQLite, fake token and salt. Set before app imports.
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_SALT"] = "test-salt"
os.environ["TELEGRAM_BOT_TOKEN"] = "123:TEST"
os.environ["ENABLE_TELEGRAM"] = "false"  # never start a real bot in tests, whatever .env says

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def db(session_factory):
    with session_factory() as session:
        yield session
