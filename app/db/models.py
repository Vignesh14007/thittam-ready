"""Database tables.

Privacy rule: NO table stores document images, full Aadhaar numbers or raw OCR text.
go_chunks holds PUBLIC text from official scheme pages / G.O.s only (for RAG).
"""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

# JSONB on PostgreSQL, plain JSON elsewhere (lets tests run on SQLite)
JSONType = JSON().with_variant(JSONB(), "postgresql")

# Gemini embeddings are asked for in this size. pgvector on PostgreSQL, a JSON list on SQLite (tests).
EMBED_DIM = 768
VectorType = Vector(EMBED_DIM).with_variant(JSON(), "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # salted SHA-256 of the Telegram ID, never the raw ID
    telegram_id_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    language: Mapped[str] = mapped_column(String(2), default="en")  # "en" | "ta"
    age_18_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_version: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    checks: Mapped[list["Check"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    reminders: Mapped[list["Reminder"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    @property
    def is_onboarded(self) -> bool:
        return self.consent_at is not None and self.age_18_confirmed


class Scheme(Base):
    __tablename__ = "schemes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True)  # e.g. "tn_bc_mbc_scholarship"
    name: Mapped[str] = mapped_column(String(200))
    name_ta: Mapped[str | None] = mapped_column(String(200))
    department: Mapped[str | None] = mapped_column(String(200))
    application_deadline: Mapped[date | None] = mapped_column(Date)
    official_url: Mapped[str | None] = mapped_column(String(500))

    rules: Mapped[list["SchemeRule"]] = relationship(back_populates="scheme", cascade="all, delete-orphan")


class SchemeRule(Base):
    __tablename__ = "scheme_rules"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scheme_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schemes.id", ondelete="CASCADE"))
    rule: Mapped[dict] = mapped_column(JSONType)
    source_go: Mapped[str | None] = mapped_column(String(100))
    source_page: Mapped[int | None] = mapped_column(Integer)

    scheme: Mapped[Scheme] = relationship(back_populates="rules")


class Check(Base):
    __tablename__ = "checks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    scheme_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schemes.id", ondelete="SET NULL"))
    readiness_score: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="checks")
    items: Mapped[list["CheckItem"]] = relationship(back_populates="check", cascade="all, delete-orphan")


class CheckItem(Base):
    __tablename__ = "check_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    check_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("checks.id", ondelete="CASCADE"))
    item_type: Mapped[str] = mapped_column(String(50))  # name_match, dob_match, income_valid ...
    status: Mapped[str] = mapped_column(String(10))  # pass | warn | fail
    fix_instruction: Mapped[str | None] = mapped_column(Text)
    citation: Mapped[str | None] = mapped_column(String(200))

    check: Mapped[Check] = relationship(back_populates="items")


class Reminder(Base):
    __tablename__ = "reminders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    reminder_type: Mapped[str] = mapped_column(String(50))
    remind_on: Mapped[date] = mapped_column(Date)

    user: Mapped[User] = relationship(back_populates="reminders")


class AuditLog(Base):
    """Kept after user deletion (with user_id removed) to prove deletion happened."""

    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(50))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GoChunk(Base):
    """A piece of PUBLIC text from an official scheme page or G.O. (data/go_pdfs/), with its embedding.

    Never personal data: only government text goes in here (filled by `python -m app.rag.ingest`).
    """

    __tablename__ = "go_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scheme_id: Mapped[str] = mapped_column(String(50), index=True)  # e.g. "pudhumai_penn"
    source_url: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(300))
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(VectorType)
