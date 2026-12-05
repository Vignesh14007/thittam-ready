import os

# Test settings: in-memory SQLite, fake token and salt. Set before app imports.
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_SALT"] = "test-salt"
os.environ["TELEGRAM_BOT_TOKEN"] = "123:TEST"
os.environ["ENABLE_TELEGRAM"] = "false"  # never start a real bot in tests, whatever .env says
os.environ["ENABLE_CLOUD_OCR"] = "false"  # never call the real Mistral API in tests
os.environ["MISTRAL_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""  # never call the real Gemini API in tests (tests that need it mock it)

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


@pytest.fixture(autouse=True)
def reset_upload_limit():
    """Every test starts with a fresh upload rate limit (all tests share the "testclient" IP)."""
    from app.web.routes import upload_limiter
    upload_limiter.reset()
    yield
    upload_limiter.reset()
