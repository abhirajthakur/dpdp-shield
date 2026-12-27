"""SQLite audit log store.

Only masked text is recorded -- never raw PII. Every entry carries a
``user_id``.
"""

from __future__ import annotations

import sqlite3

from dpdp_shield.domain.models import AuditEntry
from dpdp_shield.domain.ports import AuditLog


class SQLiteAuditLog(AuditLog):
    """SQLite-backed audit log."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self) -> None:
        import os

        os.makedirs(os.path.dirname(self._db_path), exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    consent_ref TEXT NOT NULL,
                    masked_text TEXT NOT NULL,
                    tokens_count INTEGER NOT NULL,
                    timestamp TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT ""
                )
                """
            )
            conn.commit()

    def append(self, entry: AuditEntry) -> None:
        """Append an audit entry (masked text only -- never raw PII)."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_entries
                (user_id, purpose, consent_ref, masked_text, tokens_count,
                 timestamp, decision, reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.user_id,
                    entry.purpose,
                    entry.consent_ref,
                    entry.masked_text,
                    entry.tokens_count,
                    entry.timestamp,
                    entry.decision,
                    entry.reason,
                ),
            )
            conn.commit()

    def entries_for_user(self, user_id: str) -> list[AuditEntry]:
        """Return audit entries for ``user_id`` (masked text only)."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, purpose, consent_ref, masked_text, tokens_count,
                       timestamp, decision, reason
                FROM audit_entries WHERE user_id = ?
                ORDER BY id
                """,
                (user_id,),
            ).fetchall()
        return [
            AuditEntry(
                user_id=r[0],
                purpose=r[1],
                consent_ref=r[2],
                masked_text=r[3],
                tokens_count=r[4],
                timestamp=r[5],
                decision=r[6],
                reason=r[7],
            )
            for r in rows
        ]
