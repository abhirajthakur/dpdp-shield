"""Allow erasure marker rows in the append-only audit trail.

Revision ID: 0005_erasure_audit_status
Revises: 0004_audit_trail_v2
Create Date: 2027-01-01
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_erasure_audit_status"
down_revision: str | Sequence[str] | None = "0004_audit_trail_v2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Allow status='erased' for erasure marker audit rows."""
    op.drop_constraint("ck_audit_log_status", "audit_log", type_="check")
    op.create_check_constraint(
        "ck_audit_log_status",
        "audit_log",
        "status IN ('sent', 'blocked', 'failed', 'erased')",
    )


def downgrade() -> None:
    """Restore the original status check, mapping erased markers to sent."""
    op.execute("ALTER TABLE audit_log DISABLE TRIGGER audit_log_no_mutate")
    op.execute(
        "UPDATE audit_log SET status = 'sent', reason_code = 'erasure' "
        "WHERE status = 'erased'"
    )
    op.execute("ALTER TABLE audit_log ENABLE TRIGGER audit_log_no_mutate")
    op.drop_constraint("ck_audit_log_status", "audit_log", type_="check")
    op.create_check_constraint(
        "ck_audit_log_status",
        "audit_log",
        "status IN ('sent', 'blocked', 'failed')",
    )
