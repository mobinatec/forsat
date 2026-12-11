"""Add explicit profession and canonical service taxonomy levels."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011_profession_service_taxonomy"
down_revision = "0010_admin_email_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "professions" not in tables:
        op.create_table(
            "professions",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id"), nullable=False),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("slug", sa.String(length=180), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        )
    inspector = sa.inspect(bind)
    indexes = {x["name"] for x in inspector.get_indexes("professions")}
    if "ix_professions_category_id" not in indexes:
        op.create_index("ix_professions_category_id", "professions", ["category_id"])
    if "ix_professions_slug" not in indexes:
        op.create_index("ix_professions_slug", "professions", ["slug"], unique=True)

    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "catalog_services" not in tables:
        op.create_table(
            "catalog_services",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("profession_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("professions.id"), nullable=False),
            sa.Column("title", sa.String(length=180), nullable=False),
            sa.Column("slug", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        )
    inspector = sa.inspect(bind)
    indexes = {x["name"] for x in inspector.get_indexes("catalog_services")}
    if "ix_catalog_services_profession_id" not in indexes:
        op.create_index("ix_catalog_services_profession_id", "catalog_services", ["profession_id"])
    if "ix_catalog_services_slug" not in indexes:
        op.create_index("ix_catalog_services_slug", "catalog_services", ["slug"], unique=True)


def downgrade() -> None:
    # Preserve taxonomy records on rollback; schema removal is intentionally manual.
    pass
