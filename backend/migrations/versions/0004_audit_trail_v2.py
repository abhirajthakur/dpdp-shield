"""Replace masked audit text with structured, immutable audit rows.

Revision ID: 0004_audit_trail_v2
Revises: 0003_add_session_token
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

# revision identifiers, used by Alembic.
revision: str = "0004_audit_trail_v2"
down_revision: str | Sequence[str] | None = "0003_add_session_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LEGACY_OWNER = "00000000-0000-0000-0000-000000000000"


def upgrade() -> None:
    """Upgrade schema without copying masked message text."""
    op.add_column("audit_log", sa.Column("owner_user_id", PG_UUID(as_uuid=True), nullable=True))
    op.add_column("audit_log", sa.Column("end_user_id", sa.Text(), nullable=True))
    op.add_column("audit_log", sa.Column("provider", sa.Text(), nullable=True))
    op.add_column("audit_log", sa.Column("model", sa.Text(), nullable=True))
    op.add_column(
        "audit_log",
        sa.Column(
            "pii_counts",
            JSONB(),
            nullable=True,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column("audit_log", sa.Column("status", sa.Text(), nullable=True))
    op.add_column(
        "audit_log",
        sa.Column("reason_code", sa.Text(), nullable=True, server_default=sa.text("''")),
    )

    op.drop_constraint(
        "fk_audit_log_api_key_id_api_keys",
        "audit_log",
        type_="foreignkey",
    )

    # Keep only non-sensitive fields. Masked message text is deliberately
    # dropped, never copied. Existing allow/block rows map to sent/blocked.
    op.execute(
        f"""
        UPDATE audit_log
        SET owner_user_id = COALESCE(
                (SELECT api_keys.user_id FROM api_keys WHERE api_keys.id = audit_log.api_key_id),
                '{_LEGACY_OWNER}'::uuid
            ),
            end_user_id = user_id,
            provider = 'unknown',
            model = 'unknown',
            pii_counts = '{{}}'::jsonb,
            status = CASE WHEN decision = 'allow' THEN 'sent' ELSE 'blocked' END,
            reason_code = reason
        """
    )

    op.alter_column("audit_log", "owner_user_id", nullable=False)
    op.alter_column("audit_log", "purpose", nullable=True)
    op.alter_column("audit_log", "consent_ref", nullable=True)
    op.alter_column("audit_log", "provider", nullable=False)
    op.alter_column("audit_log", "model", nullable=False)
    op.alter_column("audit_log", "pii_counts", nullable=False)
    op.alter_column("audit_log", "status", nullable=False)
    op.alter_column("audit_log", "reason_code", nullable=False)

    op.alter_column(
        "audit_log",
        "timestamp",
        type_=sa.DateTime(timezone=True),
        postgresql_using="timestamp::timestamptz",
        existing_type=sa.Text(),
        existing_nullable=False,
    )

    op.drop_column("audit_log", "user_id")
    op.drop_column("audit_log", "masked_text")
    op.drop_column("audit_log", "tokens_count")
    op.drop_column("audit_log", "decision")
    op.drop_column("audit_log", "reason")

    op.create_check_constraint(
        "ck_audit_log_status",
        "audit_log",
        "status IN ('sent', 'blocked', 'failed')",
    )
    op.create_index(
        "ix_audit_log_api_key_timestamp",
        "audit_log",
        ["api_key_id", "timestamp"],
    )
    op.create_index(
        "ix_audit_log_api_key_end_user_timestamp",
        "audit_log",
        ["api_key_id", "end_user_id", "timestamp"],
    )

    op.execute(
        """
        CREATE FUNCTION audit_log_reject_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_log is append-only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_log_no_mutate
        BEFORE UPDATE OR DELETE ON audit_log
        FOR EACH ROW EXECUTE FUNCTION audit_log_reject_mutation();
        """
    )


def downgrade() -> None:
    """Downgrade schema (masked text cannot be reconstructed)."""
    op.execute("DROP TRIGGER IF EXISTS audit_log_no_mutate ON audit_log")
    op.execute("DROP FUNCTION IF EXISTS audit_log_reject_mutation()")

    op.drop_index("ix_audit_log_api_key_end_user_timestamp", table_name="audit_log")
    op.drop_index("ix_audit_log_api_key_timestamp", table_name="audit_log")
    op.drop_constraint("ck_audit_log_status", "audit_log", type_="check")

    op.add_column("audit_log", sa.Column("user_id", sa.Text(), nullable=True))
    op.add_column("audit_log", sa.Column("masked_text", sa.Text(), nullable=True))
    op.add_column("audit_log", sa.Column("tokens_count", sa.Integer(), nullable=True))
    op.add_column("audit_log", sa.Column("decision", sa.Text(), nullable=True))
    op.add_column("audit_log", sa.Column("reason", sa.Text(), nullable=True))

    op.execute(
        """
        UPDATE audit_log
        SET user_id = COALESCE(end_user_id, ''),
            purpose = COALESCE(purpose, ''),
            consent_ref = COALESCE(consent_ref, ''),
            masked_text = '',
            tokens_count = COALESCE(
                (SELECT sum(value::int) FROM jsonb_each_text(pii_counts)),
                0
            ),
            decision = CASE WHEN status = 'sent' THEN 'allow' ELSE 'block' END,
            reason = reason_code
        """
    )

    op.alter_column("audit_log", "user_id", nullable=False)
    op.alter_column("audit_log", "purpose", nullable=False)
    op.alter_column("audit_log", "consent_ref", nullable=False)
    op.alter_column(
        "audit_log",
        "masked_text",
        nullable=False,
        server_default=sa.text("''"),
    )
    op.alter_column(
        "audit_log",
        "tokens_count",
        nullable=False,
        server_default=sa.text("0"),
    )
    op.alter_column("audit_log", "decision", nullable=False)
    op.alter_column(
        "audit_log",
        "reason",
        nullable=False,
        server_default=sa.text("''"),
    )

    op.alter_column(
        "audit_log",
        "timestamp",
        type_=sa.Text(),
        postgresql_using="timestamp::text",
        existing_type=sa.DateTime(timezone=True),
        existing_nullable=False,
    )

    op.drop_column("audit_log", "owner_user_id")
    op.drop_column("audit_log", "end_user_id")
    op.drop_column("audit_log", "provider")
    op.drop_column("audit_log", "model")
    op.drop_column("audit_log", "pii_counts")
    op.drop_column("audit_log", "status")
    op.drop_column("audit_log", "reason_code")

    op.create_foreign_key(
        "fk_audit_log_api_key_id_api_keys",
        "audit_log",
        "api_keys",
        ["api_key_id"],
        ["id"],
        ondelete="CASCADE",
    )
