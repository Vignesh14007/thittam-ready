"""User data operations. Every function takes a Session, so tests can use SQLite."""
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import AuditLog, User, utcnow
from app.privacy.consent import CONSENT_VERSION


def _log(db: Session, user: User | None, action: str) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action))


def get_user(db: Session, id_hash: str) -> User | None:
    return db.scalar(select(User).where(User.telegram_id_hash == id_hash))


def get_or_create_user(db: Session, id_hash: str) -> User:
    user = get_user(db, id_hash)
    if user is None:
        user = User(telegram_id_hash=id_hash)
        db.add(user)
        db.flush()
        _log(db, user, "user_created")
    else:
        user.last_active_at = utcnow()
    db.commit()
    return user


def set_language(db: Session, user: User, lang: str) -> None:
    user.language = lang if lang in ("en", "ta") else "en"
    db.commit()


def record_consent(db: Session, user: User) -> None:
    user.consent_at = utcnow()
    user.consent_version = CONSENT_VERSION
    _log(db, user, f"consent_given_v{CONSENT_VERSION}")
    db.commit()


def confirm_age(db: Session, user: User) -> None:
    user.age_18_confirmed = True
    _log(db, user, "age_18_confirmed")
    db.commit()


def delete_user(db: Session, user: User) -> None:
    """Right to erasure: removes the user and all linked checks/reminders.
    The audit row is kept without a user link, as proof of deletion."""
    db.execute(update(AuditLog).where(AuditLog.user_id == user.id).values(user_id=None))
    db.add(AuditLog(user_id=None, action="user_deleted"))
    db.delete(user)
    db.commit()


def purge_inactive_users(db: Session, days: int) -> int:
    """Delete users inactive for `days`. Telegram v2 only; run daily by cron. Returns count deleted."""
    cutoff = utcnow() - timedelta(days=days)
    old = db.scalars(select(User).where(User.last_active_at < cutoff)).all()
    for user in old:
        db.execute(update(AuditLog).where(AuditLog.user_id == user.id).values(user_id=None))
        db.delete(user)
    if old:
        db.add(AuditLog(user_id=None, action=f"auto_purged_{len(old)}"))
    db.commit()
    return len(old)
