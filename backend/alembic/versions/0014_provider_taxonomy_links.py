"""Connect provider profiles and offered services to the canonical taxonomy."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0014_provider_taxonomy_links"
down_revision = "0013_provider_onboarding_drafts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "provider_profiles",
        sa.Column("profession_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_provider_profiles_profession_id_professions",
        "provider_profiles", "professions", ["profession_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_provider_profiles_profession_id", "provider_profiles", ["profession_id"])
    op.add_column(
        "services",
        sa.Column("catalog_service_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_services_catalog_service_id_catalog_services",
        "services", "catalog_services", ["catalog_service_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_services_catalog_service_id", "services", ["catalog_service_id"])


def downgrade() -> None:
    op.drop_index("ix_services_catalog_service_id", table_name="services")
    op.drop_constraint("fk_services_catalog_service_id_catalog_services", "services", type_="foreignkey")
    op.drop_column("services", "catalog_service_id")
    op.drop_index("ix_provider_profiles_profession_id", table_name="provider_profiles")
    op.drop_constraint("fk_provider_profiles_profession_id_professions", "provider_profiles", type_="foreignkey")
    op.drop_column("provider_profiles", "profession_id")
