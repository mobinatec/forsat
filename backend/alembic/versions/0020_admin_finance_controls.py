"""Add administrator wallet controls and financial audit events."""

from alembic import op
import sqlalchemy as sa

revision = "0020_admin_finance_controls"
down_revision = "0019_wallet_payments_calls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("wallet_accounts", sa.Column("is_frozen", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("wallet_accounts", sa.Column("frozen_reason", sa.String(length=500), nullable=True))
    op.create_table(
        "finance_admin_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("admin_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("wallet_account_id", sa.Uuid(), sa.ForeignKey("wallet_accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("action IN ('freeze','unfreeze')", name="ck_finance_admin_event_action"),
    )
    op.create_index("ix_finance_admin_events_wallet_account_id", "finance_admin_events", ["wallet_account_id"])
    op.create_index("ix_finance_admin_events_admin_user_id", "finance_admin_events", ["admin_user_id"])


def downgrade() -> None:
    op.drop_index("ix_finance_admin_events_admin_user_id", table_name="finance_admin_events")
    op.drop_index("ix_finance_admin_events_wallet_account_id", table_name="finance_admin_events")
    op.drop_table("finance_admin_events")
    op.drop_column("wallet_accounts", "frozen_reason")
    op.drop_column("wallet_accounts", "is_frozen")
