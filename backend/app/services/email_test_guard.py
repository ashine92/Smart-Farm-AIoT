"""Optional transport safety boundary for local tests. No production recipient.

Persist before sending: failures/timeouts consume the cap and are not retried.
Only hashes and transport states are stored, never content or credentials.
"""
import hashlib
import sqlite3
from email.utils import getaddresses
from pathlib import Path

from app.core.config import get_settings


class EmailTestBlocked(RuntimeError):
    pass


def reserve_email(recipient, subject, body, settings=None):
    settings = settings or get_settings()
    if not settings.email_test_mode:
        return None
    allowed = {x.strip().lower() for x in settings.email_test_allowed_recipients.split(",") if x.strip()}
    parsed = getaddresses([recipient])
    # A single plain mailbox only; no CC/BCC/list/header injection.
    if "\r" in recipient or "\n" in recipient or len(parsed) != 1 or parsed[0][0] or parsed[0][1].lower() != recipient.strip().lower() or recipient.strip().lower() not in allowed:
        raise EmailTestBlocked("Email blocked by test transport allowlist")
    key = hashlib.sha256((recipient.lower() + "\0" + subject + "\0" + body).encode()).hexdigest()
    path = Path(settings.email_test_ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30, isolation_level=None)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS emails (key TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM emails WHERE key=?", (key,)).fetchone():
            raise EmailTestBlocked("Duplicate email blocked by test transport")
        if db.execute("SELECT COUNT(*) FROM emails").fetchone()[0] >= settings.email_test_max_messages:
            raise EmailTestBlocked("Email test transport cap reached")
        db.execute("INSERT INTO emails(key,status) VALUES(?,'reserved')", (key,))
        db.commit()
    finally:
        db.close()
    return str(path), key


def finish_email(receipt, status):
    if receipt is None:
        return
    if status not in {"smtp_accepted", "api_accepted", "failed"}:
        raise ValueError("Transport acceptance does not prove delivery")
    with sqlite3.connect(receipt[0], timeout=30) as db:
        db.execute("UPDATE emails SET status=? WHERE key=?", (status, receipt[1]))
