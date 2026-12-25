"""Encrypted SQLite vault for PII values.

Real values are stored encrypted at rest (Fernet), scoped by ``user_id``.
Only tokens leave this module.
"""

from __future__ import annotations

import sqlite3

from cryptography.fernet import Fernet

from dpdp_shield.domain.models import ErasureReceipt
from dpdp_shield.domain.ports import ErasureStore, Vault


class SQLiteVault(Vault, ErasureStore):
    """SQLite-backed encrypted vault.

    Every stored record carries a ``user_id``. Values are encrypted with
    Fernet before being written to SQLite and decrypted only when retrieved
    by the owning user.
    """

    def __init__(self, db_path: str, encryption_key: str) -> None:
        self._db_path = db_path
        key = encryption_key.encode() if isinstance(encryption_key, str) else encryption_key
        self._fernet = Fernet(key)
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
                CREATE TABLE IF NOT EXISTS vault_entries (
                    user_id TEXT NOT NULL,
                    token TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    encrypted_value TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, token)
                )
                """
            )
            conn.commit()

    def _next_number(self, user_id: str, kind: str) -> int:
        prefix = f"<{kind.upper()}_"
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM vault_entries WHERE user_id = ? AND token LIKE ?",
                (user_id, prefix + "%"),
            ).fetchone()
        return (row[0] if row else 0) + 1

    def store(self, user_id: str, kind: str, value: str) -> str:
        """Encrypt and store ``value`` for ``user_id``, returning a token."""
        token = f"<{kind.upper()}_{self._next_number(user_id, kind)}>"
        encrypted = self._fernet.encrypt(value.encode("utf-8")).decode("utf-8")
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO vault_entries (user_id, token, kind, encrypted_value) VALUES (?, ?, ?, ?)",
                (user_id, token, kind, encrypted),
            )
            conn.commit()
        return token

    def retrieve(self, user_id: str, token: str) -> str | None:
        """Return the original value for ``token`` owned by ``user_id``.

        Returns ``None`` if unknown or owned by another user.
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT encrypted_value FROM vault_entries WHERE user_id = ? AND token = ?",
                (user_id, token),
            ).fetchone()
        if row is None:
            return None
        return self._fernet.decrypt(row[0].encode("utf-8")).decode("utf-8")

    def delete_user(self, user_id: str) -> int:
        """Delete all vault entries for ``user_id``. Returns count deleted."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM vault_entries WHERE user_id = ?", (user_id,))
            conn.commit()
            return cur.rowcount or 0

    def list_users(self) -> list[str]:
        """Return all user IDs that have data in this store."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT user_id FROM vault_entries"
            ).fetchall()
        return sorted([r[0] for r in rows])

    def get_user_data(self, user_id: str) -> list[dict]:
        """Return masked token data for ``user_id`` (never raw PII)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT token, kind FROM vault_entries WHERE user_id = ?",
                (user_id,),
            ).fetchall()
        return [
            {
                "id": f"vault:{token}",
                "masked_text": token,
                "kind": kind,
                "metadata": {"store": "vault"},
            }
            for token, kind in rows
        ]

    def erase(self, user_id: str) -> ErasureReceipt:
        """Erase ``user_id``'s data from this store.

        Returns a receipt describing what was deleted. Vault data has no
        legal retention requirement beyond the user's erasure request.
        """
        user_data = self.get_user_data(user_id)
        self.delete_user(user_id)

        deleted_descriptions = [f"vault:{item['id'].split(':', 1)[1]}" for item in user_data]

        return ErasureReceipt(
            deleted=deleted_descriptions,
            retained=[],
        )
