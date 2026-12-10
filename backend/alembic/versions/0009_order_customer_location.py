"""Persist customer location on service orders."""
from alembic import op
import sqlalchemy as sa

revision = "0009_order_customer_location"
down_revision = "0008_order_dispatch_modes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("orders")}
    if "location_latitude" not in columns:
        op.add_column("orders", sa.Column("location_latitude", sa.Float(), nullable=True))
    if "location_longitude" not in columns:
        op.add_column("orders", sa.Column("location_longitude", sa.Float(), nullable=True))


def downgrade() -> None:
    # Preserve customer order history and the location needed to fulfill it.
    pass
