"""Add explicit user roles and auditable provider verification."""
from alembic import op
import sqlalchemy as sa

revision = "0004_provider_verification_and_roles"
down_revision = "0003_service_locations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=20), nullable=False, server_default="customer"),
    )
    op.create_check_constraint(
        "ck_users_role", "users", "role IN ('customer', 'provider', 'admin')"
    )
    op.add_column(
        "provider_profiles",
        sa.Column("verification_status", sa.String(length=20), nullable=False, server_default="pending"),
    )
    op.add_column(
        "provider_profiles",
        sa.Column("verification_reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "provider_profiles",
        sa.Column("verification_reviewed_by_user_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_provider_profiles_reviewed_by",
        "provider_profiles",
        "users",
        ["verification_reviewed_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_provider_profiles_verification_status",
        "provider_profiles",
        "verification_status IN ('pending', 'approved', 'rejected')",
    )
    op.execute(
        "UPDATE provider_profiles SET verification_status = "
        "CASE WHEN is_verified THEN 'approved' ELSE 'pending' END"
    )


def downgrade() -> None:
    op.drop_constraint("ck_provider_profiles_verification_status", "provider_profiles", type_="check")
    op.drop_constraint("fk_provider_profiles_reviewed_by", "provider_profiles", type_="foreignkey")
    op.drop_column("provider_profiles", "verification_reviewed_by_user_id")
    op.drop_column("provider_profiles", "verification_reviewed_at")
    op.drop_column("provider_profiles", "verification_status")
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_column("users", "role")
