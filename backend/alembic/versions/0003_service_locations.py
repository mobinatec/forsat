"""Ensure the PostGIS service-location table and spatial index exist."""

from alembic import op

revision = "0003_service_locations"
down_revision = "0002_otp_challenges"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("""
        CREATE TABLE IF NOT EXISTS service_locations (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            service_id UUID NOT NULL REFERENCES services(id) ON DELETE CASCADE,
            label VARCHAR(160),
            location GEOGRAPHY(POINT, 4326) NOT NULL,
            radius_meters INTEGER NOT NULL DEFAULT 10000 CHECK (radius_meters > 0)
        )
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_service_locations_geo
        ON service_locations USING GIST(location)
    """)


def downgrade() -> None:
    # Preserve location data; this migration is intentionally non-destructive.
    pass
