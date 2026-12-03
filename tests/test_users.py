from datetime import timedelta

from sqlalchemy import func, select

from app.db import users
from app.db.models import AuditLog, Check, User, utcnow
from app.privacy.consent import CONSENT_VERSION


def test_onboarding_flow(db):
    user = users.get_or_create_user(db, "h1")
    assert not user.is_onboarded

    users.set_language(db, user, "ta")
    users.record_consent(db, user)
    assert not user.is_onboarded  # still needs age check

    users.confirm_age(db, user)
    assert user.is_onboarded
    assert user.language == "ta"
    assert user.consent_version == CONSENT_VERSION


def test_get_or_create_returns_same_user(db):
    a = users.get_or_create_user(db, "h2")
    b = users.get_or_create_user(db, "h2")
    assert a.id == b.id


def test_invalid_language_defaults_to_english(db):
    user = users.get_or_create_user(db, "h3")
    users.set_language(db, user, "fr")
    assert user.language == "en"


def test_delete_removes_user_and_checks_but_keeps_anonymous_audit(db):
    user = users.get_or_create_user(db, "h4")
    db.add(Check(user_id=user.id, readiness_score=60))
    db.commit()

    users.delete_user(db, user)

    assert db.scalar(select(func.count()).select_from(User)) == 0
    assert db.scalar(select(func.count()).select_from(Check)) == 0
    logs = db.scalars(select(AuditLog)).all()
    assert any(log.action == "user_deleted" for log in logs)
    assert all(log.user_id is None for log in logs)


def test_purge_inactive_users(db):
    old = users.get_or_create_user(db, "old")
    users.get_or_create_user(db, "new")
    old.last_active_at = utcnow() - timedelta(days=40)
    db.commit()

    assert users.purge_inactive_users(db, days=30) == 1
    assert users.get_user(db, "old") is None
    assert users.get_user(db, "new") is not None
