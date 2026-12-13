"""Add provider profile avatar image reference."""

from alembic import op
import sqlalchemy as sa

revision = "0022_provider_avatar"
down_revision = "0021_marketplace_trust_loyalty"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("provider_profiles")}
    if "avatar_file_name" not in columns:
        op.add_column("provider_profiles", sa.Column("avatar_file_name", sa.String(length=80), nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("provider_profiles")}
    if "avatar_file_name" in columns:
        op.drop_column("provider_profiles", "avatar_file_name")
