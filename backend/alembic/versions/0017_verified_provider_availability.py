"""Require provider verification before accepting new orders."""

from alembic import op
import sqlalchemy as sa

revision = "0017_verified_provider_availability"
down_revision = "0016_provider_taxonomy_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "provider_profiles",
        "is_accepting_orders",
        existing_type=sa.Boolean(),
        server_default=sa.false(),
        existing_nullable=False,
    )
    op.execute(
        sa.text(
            """
            UPDATE provider_profiles
            SET is_accepting_orders = FALSE
            WHERE (verification_status <> 'approved' OR is_verified IS NOT TRUE)
              AND (bio IS NULL OR bio NOT ILIKE '%صرفاً نمونه نمایشی سامانه فرصت%')
            """
        )
    )


def downgrade() -> None:
    op.alter_column(
        "provider_profiles",
        "is_accepting_orders",
        existing_type=sa.Boolean(),
        server_default=None,
        existing_nullable=False,
    )
