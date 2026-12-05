import logging

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db.models import Base

logger = logging.getLogger(__name__)


def normalise_db_url(url: str) -> str:
    """Accept a URL copied straight from Neon (or Render/Heroku style) and make it work with our driver.

    - "postgres://" / "postgresql://" -> "postgresql+psycopg://" (we install psycopg 3, not psycopg2)
    - a Neon host without sslmode gets sslmode=require (Neon refuses plain connections anyway)
    Other query options (e.g. channel_binding=require) are kept as they are.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    parsed = make_url(url)
    if parsed.host and parsed.host.endswith(".neon.tech") and "sslmode" not in parsed.query:
        return parsed.update_query_dict({"sslmode": "require"}).render_as_string(hide_password=False)
    return url


def _engine_options(url: str) -> dict:
    if not url.startswith("postgresql"):
        return {}
    # Small pool: one worker on a 512 MB server. Neon closes idle connections when it scales to zero,
    # so recycle after 5 min and ping before use (pool_pre_ping) instead of failing on a dead connection.
    return {"pool_size": 2, "max_overflow": 2, "pool_recycle": 300, "connect_args": {"connect_timeout": 10}}


DATABASE_URL = normalise_db_url(get_settings().database_url)
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **_engine_options(DATABASE_URL))
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    """Create tables if they don't exist. (Alembic migrations can replace this later.)"""
    if engine.dialect.name == "postgresql":  # pgvector, for the go_chunks table (RAG)
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)


def try_init_db() -> bool:
    """init_db for app start-up. The website works without the database (explanations fall back to the
    static text), so a database that is down or asleep must not stop the site from starting."""
    try:
        init_db()
        return True
    except Exception as e:  # noqa: BLE001 - any DB problem: log the kind only (the URL holds a password)
        logger.warning("Database not reachable at start-up (%s): website runs, explanations use static text",
                       type(e).__name__)
        return False
