"""Add provider portfolio media metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_provider_portfolio"
down_revision = "0005_provider_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table("provider_portfolio_items"):
        return
    op.create_table(
        "provider_portfolio_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("provider_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(80), nullable=False, server_default="سایر"),
        sa.Column("media_type", sa.String(12), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False, unique=True),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("media_type IN ('image', 'video')", name="ck_portfolio_media_type"),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_portfolio_file_size_positive"),
    )
    op.create_index("ix_provider_portfolio_items_provider_id", "provider_portfolio_items", ["provider_id"])


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("provider_portfolio_items"):
        op.drop_table("provider_portfolio_items")
