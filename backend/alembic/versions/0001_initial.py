"""Create or reconcile the initial Forsat schema.

This migration is intentionally safe for databases previously initialized
with database/init.sql: existing tables are preserved and missing tables added.
"""
from alembic import op
import sqlalchemy as sa

from app.db import Base
from app import models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    bind = op.get_bind()
    initial_tables = [table for table in Base.metadata.sorted_tables if table.name != "otp_challenges"]\n    Base.metadata.create_all(bind=bind, checkfirst=True, tables=initial_tables)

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
    op.execute("""
        INSERT INTO categories (title, slug, sort_order)
        VALUES
            ('خانه و تعمیرات', 'home-repair', 10),
            ('نظافت و پذیرایی', 'cleaning', 20),
            ('آموزش', 'education', 30),
            ('حمل‌ونقل و اسباب‌کشی', 'moving', 40),
            ('دیجیتال و فناوری', 'digital', 50)
        ON CONFLICT (slug) DO NOTHING
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS service_locations")
    Base.metadata.drop_all(bind=op.get_bind(), checkfirst=True)
