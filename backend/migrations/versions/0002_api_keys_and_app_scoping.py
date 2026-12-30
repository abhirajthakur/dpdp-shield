"""Add users table, API keys, and api_key_id scoping to audit log.

Removes the vault table (DPDP Shield no longer stores end customer PII).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

# revision identifiers, used by Alembic.
revision: str = "0002_api_keys_app_scoping"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Drop vault_entries table (vault removed - stateless masking only)
    op.drop_table("vault_entries")

    # Create users table (internal platform users who own API keys)
    op.create_table(
        "users",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    # Create api_keys table
    op.create_table(
        "api_keys",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            PG_UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("api_key_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("api_key_hash", name="uq_api_keys_api_key_hash"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )

    # Add api_key_id to audit_log
    op.add_column(
        "audit_log",
        sa.Column("api_key_id", PG_UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        "UPDATE audit_log SET api_key_id = '00000000-0000-0000-0000-000000000000' WHERE api_key_id IS NULL"
    )
    op.alter_column("audit_log", "api_key_id", nullable=False)
    op.create_foreign_key(
        "fk_audit_log_api_key_id_api_keys",
        "audit_log",
        "api_keys",
        ["api_key_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_audit_log_api_key_id_api_keys", "audit_log", type_="foreignkey")
    op.drop_column("audit_log", "api_key_id")

    op.drop_table("api_keys")
    op.drop_table("users")

    op.create_table(
        "vault_entries",
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("encrypted_value", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", "token"),
    )
