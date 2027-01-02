"""Postgres user store for internal platform users."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.users import User as UserRow
from dpdp_shield.domain.models import User
from dpdp_shield.domain.ports import UserStore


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

    def get_password_hash(self, user_id: uuid.UUID) -> str | None:
        """Return the stored password hash for ``user_id``, or ``None``."""
        return self._session.scalar(
            select(UserRow.password_hash).where(UserRow.id == user_id)
        )

    def create_user(self, email: str, password_hash: str | None) -> User:
        """Create a new user with ``email`` and optional ``password_hash``."""
        user_id = uuid.uuid4()
        clean_email = email.lower().strip()
        self._session.add(
            UserRow(
                id=user_id,
                email=clean_email,
                password_hash=password_hash,
            )
        )
        self._session.commit()
        return User(id=user_id, email=clean_email)
