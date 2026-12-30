"""Postgres user store for internal platform users."""

from __future__ import annotations

import hashlib
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.users import User as UserRow
from dpdp_shield.domain.models import User
from dpdp_shield.domain.ports import UserStore


def _hash_password(password: str) -> str:
    """Return the SHA-256 hex digest of a password."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _generate_session_token() -> str:
    """Generate a random session token."""
    return secrets.token_urlsafe(32)


class PostgresUserStore(UserStore):
    """Postgres-backed user store."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        """Return the user by id, or ``None`` if not found."""
        row = self._session.get(UserRow, user_id)
        if row is None:
            return None
        return User(id=row.id, email=row.email)

    def get_user_by_email(self, email: str) -> User | None:
        """Return the user by email, or ``None`` if not found."""
        row = self._session.scalar(
            select(UserRow).where(UserRow.email == email.lower().strip())
        )
        if row is None:
            return None
        return User(id=row.id, email=row.email)

    def get_user_by_session_token(self, session_token: str) -> uuid.UUID | None:
        """Return the ``user_id`` that owns ``session_token``, or ``None``."""
        row = self._session.scalar(
            select(UserRow.id).where(UserRow.session_token == session_token)
        )
        return row

    def create_user(self, email: str, password_hash: str) -> User:
        """Create a new user with ``email`` and ``password_hash``."""
        user_id = uuid.uuid4()
        session_token = _generate_session_token()
        self._session.add(
            UserRow(
                id=user_id,
                email=email.lower().strip(),
                password_hash=password_hash,
                session_token=session_token,
            )
        )
        self._session.commit()
        return User(id=user_id, email=email.lower().strip())

    def verify_password(self, email: str, password: str) -> uuid.UUID | None:
        """Verify email+password, return ``user_id`` or ``None``."""
        clean_email = email.lower().strip()
        row = self._session.scalar(
            select(UserRow).where(UserRow.email == clean_email)
        )
        if row is None:
            return None
        if row.password_hash != hashlib.sha256(password.encode("utf-8")).hexdigest():
            return None
        # Generate a new session token on successful login
        session_token = _generate_session_token()
        row.session_token = session_token
        self._session.commit()
        return row.id
