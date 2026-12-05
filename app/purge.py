"""Telegram v2 only: delete Telegram users inactive for DATA_RETENTION_DAYS.

The website (v1) stores no users, so nothing is scheduled in v1. If Telegram is ever turned on,
run this once a day (e.g. a Render cron job):

    python -m app.purge
"""
from app.config import get_settings
from app.db import users
from app.db.session import SessionLocal, init_db

if __name__ == "__main__":
    init_db()
    days = get_settings().data_retention_days
    with SessionLocal() as db:
        count = users.purge_inactive_users(db, days)
    print(f"Purged {count} inactive user(s) older than {days} days.")
