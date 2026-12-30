"""Add session_token column to users table.

Revision ID: 0003_add_session_token
Revises: 0002_api_keys_app_scoping
Create Date: 2026-12-30

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_add_session_token"
down_revision: str | Sequence[str] | None = "0002_api_keys_app_scoping"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column("session_token", sa.Text(), nullable=True, unique=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "session_token")
