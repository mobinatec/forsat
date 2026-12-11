"""Add administrative geography, customer addresses and consented provider location."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013_location_intelligence"
down_revision = "0012_order_taxonomy_service"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "geo_units",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("geo_units.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("unit_type", sa.String(32), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("name_en", sa.String(180), nullable=True),
        sa.Column("normalized_name", sa.String(180), nullable=False),
        sa.Column("code", sa.String(80), nullable=True),
        sa.Column("source", sa.String(120), nullable=False),
        sa.Column("source_license", sa.String(240), nullable=True),
        sa.Column("centroid_latitude", sa.Float(), nullable=True),
        sa.Column("centroid_longitude", sa.Float(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("unit_type IN ('country','province','county','district','city','village','tehran_region','tehran_neighborhood')", name="ck_geo_units_type"),
    )
    op.create_index("ix_geo_units_parent_id", "geo_units", ["parent_id"])
    op.create_index("ix_geo_units_unit_type", "geo_units", ["unit_type"])
    op.create_index("ix_geo_units_normalized_name", "geo_units", ["normalized_name"])
    op.create_index("ix_geo_units_code", "geo_units", ["code"], unique=True)

    op.execute("""
        CREATE TABLE geo_unit_boundaries (
            geo_unit_id UUID PRIMARY KEY REFERENCES geo_units(id) ON DELETE CASCADE,
            boundary geometry(MULTIPOLYGON, 4326) NOT NULL,
            source VARCHAR(120) NOT NULL,
            source_license VARCHAR(240),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_geo_unit_boundaries_gist ON geo_unit_boundaries USING GIST(boundary)")

    op.create_table(
        "user_addresses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geo_unit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("geo_units.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("address_line", sa.Text(), nullable=False),
        sa.Column("postal_code", sa.String(10), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_addresses_user_id", "user_addresses", ["user_id"])

    op.create_table(
        "provider_service_areas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("provider_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("geo_unit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("geo_units.id", ondelete="CASCADE"), nullable=True),
        sa.Column("radius_meters", sa.Integer(), nullable=True),
        sa.Column("center_latitude", sa.Float(), nullable=True),
        sa.Column("center_longitude", sa.Float(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("radius_meters IS NULL OR (radius_meters >= 100 AND radius_meters <= 200000)", name="ck_provider_area_radius"),
    )
    op.create_index("ix_provider_service_areas_provider_id", "provider_service_areas", ["provider_id"])

    op.create_table(
        "provider_live_locations",
        sa.Column("provider_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("provider_profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy_meters", sa.Float(), nullable=True),
        sa.Column("consented", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )

    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("location_geo_unit_id", postgresql.UUID(as_uuid=True), nullable=True))
        batch.add_column(sa.Column("location_address", sa.String(1000), nullable=True))
        batch.add_column(sa.Column("location_postal_code", sa.String(10), nullable=True))
        batch.create_foreign_key("fk_orders_location_geo_unit", "geo_units", ["location_geo_unit_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    # Location history and addresses are customer data; do not destroy them automatically.
    pass
