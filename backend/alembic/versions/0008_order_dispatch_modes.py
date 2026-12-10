"""Add explicit request modes and provider assignment to orders."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_order_dispatch_modes"
down_revision = "0007_seed_service_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("request_mode", sa.String(length=24), server_default="marketplace", nullable=False))
    op.add_column("orders", sa.Column("target_provider_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("orders", sa.Column("assigned_provider_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_orders_target_provider", "orders", "provider_profiles", ["target_provider_id"], ["id"])
    op.create_foreign_key("fk_orders_assigned_provider", "orders", "provider_profiles", ["assigned_provider_id"], ["id"])
    op.create_index("ix_orders_target_provider_id", "orders", ["target_provider_id"])
    op.create_index("ix_orders_assigned_provider_id", "orders", ["assigned_provider_id"])
    op.create_check_constraint("ck_orders_request_mode", "orders", "request_mode IN ('marketplace', 'immediate', 'selected', 'scheduled')")


def downgrade() -> None:
    op.drop_constraint("ck_orders_request_mode", "orders", type_="check")
    op.drop_index("ix_orders_assigned_provider_id", table_name="orders")
    op.drop_index("ix_orders_target_provider_id", table_name="orders")
    op.drop_constraint("fk_orders_assigned_provider", "orders", type_="foreignkey")
    op.drop_constraint("fk_orders_target_provider", "orders", type_="foreignkey")
    op.drop_column("orders", "assigned_provider_id")
    op.drop_column("orders", "target_provider_id")
    op.drop_column("orders", "request_mode")
