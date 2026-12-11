"""Store selected canonical taxonomy service on orders."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0012_order_taxonomy_service"
down_revision = "0011_profession_service_taxonomy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("orders")}
    if "taxonomy_service_id" not in columns:
        op.add_column("orders", sa.Column("taxonomy_service_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key(
            "fk_orders_taxonomy_service_id_catalog_services",
            "orders", "catalog_services", ["taxonomy_service_id"], ["id"],
        )
        op.create_index("ix_orders_taxonomy_service_id", "orders", ["taxonomy_service_id"])


def downgrade() -> None:
    # Preserve order selections and history; rollback is intentionally non-destructive.
    pass
