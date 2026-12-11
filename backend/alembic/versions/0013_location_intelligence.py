"""Add administrative geography, customer addresses and consented provider location.

The initial migration creates the latest SQLAlchemy metadata for legacy installs.
Every object here is therefore guarded so fresh installs and upgrades are both safe.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_location_intelligence"
down_revision = "0014_platform_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "geo_units" not in tables:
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
    inspector = sa.inspect(bind)
    indexes = {x["name"] for x in inspector.get_indexes("geo_units")}
    for name, columns, unique in (
        ("ix_geo_units_parent_id", ["parent_id"], False),
        ("ix_geo_units_unit_type", ["unit_type"], False),
        ("ix_geo_units_normalized_name", ["normalized_name"], False),
        ("ix_geo_units_code", ["code"], True),
    ):
        if name not in indexes:
            op.create_index(name, "geo_units", columns, unique=unique)

    op.execute("""
        CREATE TABLE IF NOT EXISTS geo_unit_boundaries (
            geo_unit_id UUID PRIMARY KEY REFERENCES geo_units(id) ON DELETE CASCADE,
            boundary geometry(MULTIPOLYGON, 4326) NOT NULL,
            source VARCHAR(120) NOT NULL,
            source_license VARCHAR(240),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_geo_unit_boundaries_gist ON geo_unit_boundaries USING GIST(boundary)")

    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "user_addresses" not in tables:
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
    inspector = sa.inspect(bind)
    if "ix_user_addresses_user_id" not in {x["name"] for x in inspector.get_indexes("user_addresses")}:
        op.create_index("ix_user_addresses_user_id", "user_addresses", ["user_id"])

    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "provider_service_areas" not in tables:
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
    inspector = sa.inspect(bind)
    if "ix_provider_service_areas_provider_id" not in {x["name"] for x in inspector.get_indexes("provider_service_areas")}:
        op.create_index("ix_provider_service_areas_provider_id", "provider_service_areas", ["provider_id"])

    inspector = sa.inspect(bind)
    if "provider_live_locations" not in set(inspector.get_table_names()):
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

    inspector = sa.inspect(bind)
    order_columns = {x["name"] for x in inspector.get_columns("orders")}
    if "location_geo_unit_id" not in order_columns:
        op.add_column("orders", sa.Column("location_geo_unit_id", postgresql.UUID(as_uuid=True), nullable=True))
    if "location_address" not in order_columns:
        op.add_column("orders", sa.Column("location_address", sa.String(1000), nullable=True))
    if "location_postal_code" not in order_columns:
        op.add_column("orders", sa.Column("location_postal_code", sa.String(10), nullable=True))
    foreign_keys = inspector.get_foreign_keys("orders")
    has_geo_fk = any(
        fk.get("referred_table") == "geo_units"
        and fk.get("constrained_columns") == ["location_geo_unit_id"]
        for fk in foreign_keys
    )
    if not has_geo_fk:
        op.create_foreign_key(
            "fk_orders_location_geo_unit", "orders", "geo_units",
            ["location_geo_unit_id"], ["id"], ondelete="SET NULL",
        )


def downgrade() -> None:
    # Preserve customer addresses, location history and geographic reference data.
    pass
