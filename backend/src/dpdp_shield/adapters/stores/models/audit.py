"""ORM model for append-only audit trail entries."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from dpdp_shield.core.database import Base


class AuditLog(Base):
    """One append-only audit trail row.

    IDs are stored without foreign keys so evidence survives key/user
    deletion. There are no update or delete paths; a database trigger also
    rejects mutations.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint(
            "status IN ('sent', 'blocked', 'failed', 'erased')",
            name="ck_audit_log_status",
        ),
        Index("ix_audit_log_api_key_timestamp", "api_key_id", "timestamp"),
        Index(
            "ix_audit_log_api_key_end_user_timestamp",
            "api_key_id",
            "end_user_id",
            "timestamp",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    api_key_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    end_user_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    pii_counts: Mapped[dict[str, int]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    reason_code: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=text("''"),
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
