"""Add loyalty, promotions, provider reputation and discipline."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0021_marketplace_trust_loyalty"
down_revision = "0020_admin_finance_controls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = {c["name"] for c in inspector.get_columns("provider_profiles")}
    for name, column in [
        ("performance_score", sa.Column("performance_score", sa.Float(), server_default="50", nullable=False)),
        ("provider_tier", sa.Column("provider_tier", sa.String(24), server_default="standard", nullable=False)),
        ("disciplinary_status", sa.Column("disciplinary_status", sa.String(24), server_default="good", nullable=False)),
        ("is_suspended", sa.Column("is_suspended", sa.Boolean(), server_default=sa.false(), nullable=False)),
        ("is_terminated", sa.Column("is_terminated", sa.Boolean(), server_default=sa.false(), nullable=False)),
    ]:
        if name not in columns:
            op.add_column("provider_profiles", column)

    if not inspector.has_table("promotion_codes"):
        op.create_table("promotion_codes",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("code", sa.String(40), nullable=False, unique=True),
            sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("discount_type", sa.String(16), nullable=False),
            sa.Column("discount_value", sa.Integer(), nullable=False),
            sa.Column("max_discount_rial", sa.BigInteger(), nullable=True),
            sa.Column("min_order_rial", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("max_uses", sa.Integer(), nullable=True),
            sa.Column("per_customer_limit", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.CheckConstraint("discount_type IN ('percent','fixed')", name="ck_promotion_discount_type"),
            sa.CheckConstraint("discount_value > 0", name="ck_promotion_discount_positive"))
    promotion_columns = {c["name"] for c in sa.inspect(conn).get_columns("promotion_codes")}
    if "customer_id" not in promotion_columns:
        op.add_column("promotion_codes", sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True))
    inspector = sa.inspect(conn)
    if "ix_promotion_codes_code" not in {i["name"] for i in inspector.get_indexes("promotion_codes")}:
        op.create_index("ix_promotion_codes_code", "promotion_codes", ["code"], unique=True)
    if "ix_promotion_codes_customer_id" not in {i["name"] for i in inspector.get_indexes("promotion_codes")}:
        op.create_index("ix_promotion_codes_customer_id", "promotion_codes", ["customer_id"])

    payment_columns = {c["name"] for c in sa.inspect(conn).get_columns("payment_intents")}
    if "promotion_id" not in payment_columns:
        op.add_column("payment_intents", sa.Column("promotion_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("promotion_codes.id", ondelete="SET NULL"), nullable=True))
    if "discount_rial" not in payment_columns:
        op.add_column("payment_intents", sa.Column("discount_rial", sa.BigInteger(), nullable=False, server_default="0"))

    if not sa.inspect(conn).has_table("promotion_redemptions"):
        op.create_table("promotion_redemptions",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("promotion_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("promotion_codes.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, unique=True),
            sa.Column("discount_rial", sa.BigInteger(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    inspector = sa.inspect(conn)
    for name, table, cols in [
        ("ix_promotion_redemptions_promotion_id", "promotion_redemptions", ["promotion_id"]),
        ("ix_promotion_redemptions_customer_id", "promotion_redemptions", ["customer_id"]),
    ]:
        if name not in {i["name"] for i in inspector.get_indexes(table)}:
            op.create_index(name, table, cols)

    if not sa.inspect(conn).has_table("loyalty_accounts"):
        op.create_table("loyalty_accounts",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("points_balance", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("lifetime_points", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("tier", sa.String(24), nullable=False, server_default="bronze"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    inspector = sa.inspect(conn)
    if "ix_loyalty_accounts_customer_id" not in {i["name"] for i in inspector.get_indexes("loyalty_accounts")}:
        op.create_index("ix_loyalty_accounts_customer_id", "loyalty_accounts", ["customer_id"], unique=True)

    if not sa.inspect(conn).has_table("loyalty_ledger_entries"):
        op.create_table("loyalty_ledger_entries",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("loyalty_accounts.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("points_delta", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(500), nullable=False),
            sa.Column("reference_type", sa.String(40), nullable=True),
            sa.Column("reference_id", sa.String(80), nullable=True),
            sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    if "ix_loyalty_ledger_entries_account_id" not in {i["name"] for i in sa.inspect(conn).get_indexes("loyalty_ledger_entries")}:
        op.create_index("ix_loyalty_ledger_entries_account_id", "loyalty_ledger_entries", ["account_id"])

    if not sa.inspect(conn).has_table("provider_violations"):
        op.create_table("provider_violations",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("provider_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("provider_profiles.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
            sa.Column("severity", sa.Integer(), nullable=False),
            sa.Column("category", sa.String(80), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("evidence_reference", sa.String(500), nullable=True),
            sa.Column("appeal_reason", sa.Text(), nullable=True),
            sa.Column("status", sa.String(24), nullable=False, server_default="under_review"),
            sa.Column("penalty_rial", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("penalty_collected_rial", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("action_taken", sa.String(32), nullable=False, server_default="review"),
            sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.CheckConstraint("severity BETWEEN 1 AND 4", name="ck_provider_violation_severity"),
            sa.CheckConstraint("status IN ('under_review','confirmed','dismissed','appealed')", name="ck_provider_violation_status"))
    violation_columns = {c["name"] for c in sa.inspect(conn).get_columns("provider_violations")}
    if "penalty_collected_rial" not in violation_columns:
        op.add_column("provider_violations", sa.Column("penalty_collected_rial", sa.BigInteger(), nullable=False, server_default="0"))
    if "appeal_reason" not in violation_columns:
        op.add_column("provider_violations", sa.Column("appeal_reason", sa.Text(), nullable=True))
    if "ix_provider_violations_provider_id" not in {i["name"] for i in sa.inspect(conn).get_indexes("provider_violations")}:
        op.create_index("ix_provider_violations_provider_id", "provider_violations", ["provider_id"])

    wallet_checks = {c["name"]: c.get("sqltext", "") for c in sa.inspect(conn).get_check_constraints("wallet_transactions")}
    if "ck_wallet_transaction_type" in wallet_checks and "provider_penalty" not in wallet_checks["ck_wallet_transaction_type"]:
        op.drop_constraint("ck_wallet_transaction_type", "wallet_transactions", type_="check")
        wallet_checks.pop("ck_wallet_transaction_type", None)
    if "ck_wallet_transaction_type" not in wallet_checks:
        op.create_check_constraint("ck_wallet_transaction_type", "wallet_transactions",
            "transaction_type IN ('sandbox_topup','order_hold','order_release','provider_payout','order_refund','provider_penalty','provider_reward')")

    if not sa.inspect(conn).has_table("provider_rewards"):
        op.create_table("provider_rewards",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("provider_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("provider_profiles.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("amount_rial", sa.BigInteger(), nullable=False),
            sa.Column("reason", sa.String(500), nullable=False),
            sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
            sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    if "ix_provider_rewards_provider_id" not in {i["name"] for i in sa.inspect(conn).get_indexes("provider_rewards")}:
        op.create_index("ix_provider_rewards_provider_id", "provider_rewards", ["provider_id"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    for index, table in [
        ("ix_provider_rewards_provider_id", "provider_rewards"),
        ("ix_provider_violations_provider_id", "provider_violations"),
        ("ix_loyalty_ledger_entries_account_id", "loyalty_ledger_entries"),
        ("ix_loyalty_accounts_customer_id", "loyalty_accounts"),
        ("ix_promotion_redemptions_customer_id", "promotion_redemptions"),
        ("ix_promotion_redemptions_promotion_id", "promotion_redemptions"),
        ("ix_promotion_codes_code", "promotion_codes"),
    ]:
        if inspector.has_table(table) and index in {i["name"] for i in sa.inspect(conn).get_indexes(table)}:
            op.drop_index(index, table_name=table)
    violation_columns = {c["name"] for c in sa.inspect(conn).get_columns("provider_violations")} if sa.inspect(conn).has_table("provider_violations") else set()
    if "appeal_reason" in violation_columns:
        op.drop_column("provider_violations", "appeal_reason")
    if "penalty_collected_rial" in violation_columns:
        op.drop_column("provider_violations", "penalty_collected_rial")
    wallet_checks = {c["name"]: c.get("sqltext", "") for c in sa.inspect(conn).get_check_constraints("wallet_transactions")}
    if "ck_wallet_transaction_type" in wallet_checks:
        op.drop_constraint("ck_wallet_transaction_type", "wallet_transactions", type_="check")
        op.create_check_constraint("ck_wallet_transaction_type", "wallet_transactions",
            "transaction_type IN ('sandbox_topup','order_hold','order_release','provider_payout','order_refund')")
    for table in ["provider_rewards", "provider_violations", "loyalty_ledger_entries",
                  "loyalty_accounts", "promotion_redemptions"]:
        if sa.inspect(conn).has_table(table):
            op.drop_table(table)
    payment_columns = {c["name"] for c in sa.inspect(conn).get_columns("payment_intents")}
    if "discount_rial" in payment_columns:
        op.drop_column("payment_intents", "discount_rial")
    if "promotion_id" in payment_columns:
        op.drop_column("payment_intents", "promotion_id")
    if sa.inspect(conn).has_table("promotion_codes"):
        if "ix_promotion_codes_customer_id" in {i["name"] for i in sa.inspect(conn).get_indexes("promotion_codes")}:
            op.drop_index("ix_promotion_codes_customer_id", table_name="promotion_codes")
        op.drop_table("promotion_codes")
    provider_columns = {c["name"] for c in sa.inspect(conn).get_columns("provider_profiles")}
    for column in ["is_terminated", "is_suspended", "disciplinary_status", "provider_tier", "performance_score"]:
        if column in provider_columns:
            op.drop_column("provider_profiles", column)
