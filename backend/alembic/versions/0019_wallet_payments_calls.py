"""Add sandbox wallet, payment escrow and in-app call signaling."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0019_wallet_payments_calls"
down_revision = "0018_support_cases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "wallet_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("available_balance_rial", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("held_balance_rial", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_wallet_accounts_user_id", "wallet_accounts", ["user_id"], unique=True)
    op.create_table(
        "wallet_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("wallet_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("wallet_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("transaction_type", sa.String(32), nullable=False),
        sa.Column("amount_rial", sa.BigInteger(), nullable=False),
        sa.Column("available_balance_after_rial", sa.BigInteger(), nullable=False),
        sa.Column("held_balance_after_rial", sa.BigInteger(), nullable=False),
        sa.Column("reference_type", sa.String(40), nullable=True),
        sa.Column("reference_id", sa.String(80), nullable=True),
        sa.Column("idempotency_key", sa.String(100), nullable=False, unique=True),
        sa.Column("description", sa.String(240), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount_rial > 0", name="ck_wallet_transaction_amount_positive"),
        sa.CheckConstraint("transaction_type IN ('sandbox_topup','order_hold','order_release','provider_payout','order_refund')", name="ck_wallet_transaction_type"),
    )
    op.create_index("ix_wallet_transactions_wallet_account_id", "wallet_transactions", ["wallet_account_id"])
    op.create_index("ix_wallet_transactions_user_id", "wallet_transactions", ["user_id"])
    op.create_table(
        "payment_intents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount_rial", sa.BigInteger(), nullable=False),
        sa.Column("payment_method", sa.String(24), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="requires_confirmation"),
        sa.Column("idempotency_key", sa.String(100), nullable=False, unique=True),
        sa.Column("gateway_reference", sa.String(100), nullable=True, unique=True),
        sa.Column("failure_reason", sa.String(240), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount_rial > 0", name="ck_payment_intent_amount_positive"),
        sa.CheckConstraint("status IN ('requires_confirmation','succeeded','failed','settled','refunded')", name="ck_payment_intent_status"),
        sa.CheckConstraint("payment_method IN ('sandbox_card','wallet')", name="ck_payment_intent_method"),
    )
    op.create_index("ix_payment_intents_user_id", "payment_intents", ["user_id"])
    op.create_index("ix_payment_intents_order_id", "payment_intents", ["order_id"])
    op.create_table(
        "call_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("caller_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("callee_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ringing"),
        sa.Column("offer_sdp", sa.Text(), nullable=True),
        sa.Column("answer_sdp", sa.Text(), nullable=True),
        sa.Column("ice_candidates", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('ringing','accepted','rejected','ended','missed','cancelled')", name="ck_call_session_status"),
    )
    op.create_index("ix_call_sessions_order_id", "call_sessions", ["order_id"])
    op.create_index("ix_call_sessions_caller_user_id", "call_sessions", ["caller_user_id"])
    op.create_index("ix_call_sessions_callee_user_id", "call_sessions", ["callee_user_id"])


def downgrade() -> None:
    op.drop_index("ix_call_sessions_callee_user_id", table_name="call_sessions")
    op.drop_index("ix_call_sessions_caller_user_id", table_name="call_sessions")
    op.drop_index("ix_call_sessions_order_id", table_name="call_sessions")
    op.drop_table("call_sessions")
    op.drop_index("ix_payment_intents_order_id", table_name="payment_intents")
    op.drop_index("ix_payment_intents_user_id", table_name="payment_intents")
    op.drop_table("payment_intents")
    op.drop_index("ix_wallet_transactions_user_id", table_name="wallet_transactions")
    op.drop_index("ix_wallet_transactions_wallet_account_id", table_name="wallet_transactions")
    op.drop_table("wallet_transactions")
    op.drop_index("ix_wallet_accounts_user_id", table_name="wallet_accounts")
    op.drop_table("wallet_accounts")
