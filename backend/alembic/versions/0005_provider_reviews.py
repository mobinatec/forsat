"""Create verified customer reviews for completed provider orders."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_provider_reviews"
down_revision = "0004_provider_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("provider_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("provider_profiles.id"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_provider_reviews_rating"),
        sa.CheckConstraint("length(trim(comment)) >= 3", name="ck_provider_reviews_comment"),
    )
    op.create_index("ix_provider_reviews_order_id", "provider_reviews", ["order_id"])
    op.create_index("ix_provider_reviews_provider_id", "provider_reviews", ["provider_id"])
    op.create_index("ix_provider_reviews_customer_id", "provider_reviews", ["customer_id"])


def downgrade() -> None:
    op.drop_index("ix_provider_reviews_customer_id", table_name="provider_reviews")
    op.drop_index("ix_provider_reviews_provider_id", table_name="provider_reviews")
    op.drop_index("ix_provider_reviews_order_id", table_name="provider_reviews")
    op.drop_table("provider_reviews")
