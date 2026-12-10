"""Add explicit request modes and provider assignment to orders."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_order_dispatch_modes"
down_revision = "0007_seed_service_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = {item["name"] for item in inspector.get_columns("orders")}
    if "request_mode" not in columns:
        op.add_column("orders", sa.Column("request_mode", sa.String(length=24), server_default="marketplace", nullable=False))
    if "target_provider_id" not in columns:
        op.add_column("orders", sa.Column("target_provider_id", postgresql.UUID(as_uuid=True), nullable=True))
    if "assigned_provider_id" not in columns:
        op.add_column("orders", sa.Column("assigned_provider_id", postgresql.UUID(as_uuid=True), nullable=True))

    inspector = sa.inspect(conn)
    foreign_keys = {tuple(item.get("constrained_columns", [])) for item in inspector.get_foreign_keys("orders")}
    if ("target_provider_id",) not in foreign_keys:
        op.create_foreign_key("fk_orders_target_provider", "orders", "provider_profiles", ["target_provider_id"], ["id"])
    if ("assigned_provider_id",) not in foreign_keys:
        op.create_foreign_key("fk_orders_assigned_provider", "orders", "provider_profiles", ["assigned_provider_id"], ["id"])

    inspector = sa.inspect(conn)
    indexes = {item["name"] for item in inspector.get_indexes("orders")}
    if "ix_orders_target_provider_id" not in indexes:
        op.create_index("ix_orders_target_provider_id", "orders", ["target_provider_id"])
    if "ix_orders_assigned_provider_id" not in indexes:
        op.create_index("ix_orders_assigned_provider_id", "orders", ["assigned_provider_id"])

    constraints = {item["name"] for item in sa.inspect(conn).get_check_constraints("orders")}
    if "ck_orders_request_mode" not in constraints:
        op.create_check_constraint("ck_orders_request_mode", "orders", "request_mode IN ('marketplace', 'immediate', 'selected', 'scheduled')")


def downgrade() -> None:
    # Keep data intact; rollback is intentionally non-destructive for order history.
    pass
