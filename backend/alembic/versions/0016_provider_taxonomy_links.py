"""Connect provider profiles and offered services to the canonical taxonomy."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0016_provider_taxonomy_links"
down_revision = "0015_location_intelligence"
branch_labels = None
depends_on = None


def _ensure_link(table: str, column: str, target: str, constraint: str, index: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {item["name"] for item in inspector.get_columns(table)}
    if column not in columns:
        op.add_column(table, sa.Column(column, postgresql.UUID(as_uuid=True), nullable=True))

    inspector = sa.inspect(bind)
    foreign_keys = inspector.get_foreign_keys(table)
    exists = any(
        fk.get("referred_table") == target
        and fk.get("constrained_columns") == [column]
        for fk in foreign_keys
    )
    if not exists:
        op.create_foreign_key(
            constraint, table, target, [column], ["id"], ondelete="SET NULL"
        )

    indexes = {item["name"] for item in sa.inspect(bind).get_indexes(table)}
    if index not in indexes:
        op.create_index(index, table, [column])


def upgrade() -> None:
    _ensure_link(
        "provider_profiles", "profession_id", "professions",
        "fk_provider_profiles_profession_id_professions",
        "ix_provider_profiles_profession_id",
    )
    _ensure_link(
        "services", "catalog_service_id", "catalog_services",
        "fk_services_catalog_service_id_catalog_services",
        "ix_services_catalog_service_id",
    )


def downgrade() -> None:
    # Preserve provider taxonomy selections on rollback; schema removal is manual.
    pass
