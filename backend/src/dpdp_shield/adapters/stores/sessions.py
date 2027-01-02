"""Postgres session store with hashed session tokens."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.sessions import Session as SessionRow
from dpdp_shield.domain.models import UserSession
from dpdp_shield.domain.ports import SessionStore


def _to_domain(row: SessionRow) -> UserSession:
    return UserSession(
        id=row.id,
        user_id=row.user_id,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
        expires_at=row.expires_at,
    )


class PostgresSessionStore(SessionStore):
    """Create, resolve, touch and delete server-side sessions."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_session(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        created_at: datetime,
        last_seen_at: datetime,
        expires_at: datetime,
    ) -> UserSession:
        """Store a new session and return it."""
        row = SessionRow(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash=token_hash,
            created_at=created_at,
            last_seen_at=last_seen_at,
            expires_at=expires_at,
        )
        self._session.add(row)
        self._session.commit()
        self._session.refresh(row)
        return _to_domain(row)

    def get_session_by_token_hash(self, token_hash: str) -> UserSession | None:
        """Return the session matching ``token_hash``, or ``None``."""
        row = self._session.scalar(
            select(SessionRow).where(SessionRow.token_hash == token_hash)
        )
        if row is None:
            return None
        return _to_domain(row)

    def touch_session(self, session_id: uuid.UUID, last_seen_at: datetime) -> None:
        """Update ``last_seen_at`` for an existing session."""
        self._session.execute(
            update(SessionRow)
            .where(SessionRow.id == session_id)
            .values(last_seen_at=last_seen_at)
        )
        self._session.commit()

    def delete_session(self, session_id: uuid.UUID) -> None:
        """Remove a session immediately."""
        self._session.execute(delete(SessionRow).where(SessionRow.id == session_id))
        self._session.commit()
