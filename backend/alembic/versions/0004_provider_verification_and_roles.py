"""Add explicit user roles and auditable provider verification."""
from alembic import op
import sqlalchemy as sa

revision = "0004_provider_verification_and_roles"
down_revision = "0003_service_locations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    profile_columns = {column["name"] for column in inspector.get_columns("provider_profiles")}

    if "role" not in user_columns:
        op.add_column(
            "users",
            sa.Column("role", sa.String(length=20), nullable=False, server_default="customer"),
        )
    user_checks = {item["name"] for item in sa.inspect(bind).get_check_constraints("users")}
    if "ck_users_role" not in user_checks:
        op.create_check_constraint(
            "ck_users_role", "users", "role IN ('customer', 'provider', 'admin')"
        )

    if "verification_status" not in profile_columns:
        op.add_column(
            "provider_profiles",
            sa.Column("verification_status", sa.String(length=20), nullable=False, server_default="pending"),
        )
    if "verification_reviewed_at" not in profile_columns:
        op.add_column(
            "provider_profiles",
            sa.Column("verification_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "verification_reviewed_by_user_id" not in profile_columns:
        op.add_column(
            "provider_profiles",
            sa.Column("verification_reviewed_by_user_id", sa.Uuid(), nullable=True),
        )

    foreign_keys = {item["name"] for item in sa.inspect(bind).get_foreign_keys("provider_profiles")}
    if "fk_provider_profiles_reviewed_by" not in foreign_keys:
        op.create_foreign_key(
            "fk_provider_profiles_reviewed_by",
            "provider_profiles",
            "users",
            ["verification_reviewed_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
    profile_checks = {
        item["name"] for item in sa.inspect(bind).get_check_constraints("provider_profiles")
    }
    if "ck_provider_profiles_verification_status" not in profile_checks:
        op.create_check_constraint(
            "ck_provider_profiles_verification_status",
            "provider_profiles",
            "verification_status IN ('pending', 'approved', 'rejected')",
        )

    op.execute(
        "UPDATE provider_profiles SET verification_status = "
        "CASE WHEN is_verified THEN 'approved' ELSE 'pending' END"
    )
    op.execute(
        "UPDATE users SET role = 'provider' "
        "WHERE role = 'customer' AND id IN (SELECT user_id FROM provider_profiles)"
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    profile_checks = {
        item["name"] for item in inspector.get_check_constraints("provider_profiles")
    }
    if "ck_provider_profiles_verification_status" in profile_checks:
        op.drop_constraint("ck_provider_profiles_verification_status", "provider_profiles", type_="check")
    foreign_keys = {item["name"] for item in inspector.get_foreign_keys("provider_profiles")}
    if "fk_provider_profiles_reviewed_by" in foreign_keys:
        op.drop_constraint("fk_provider_profiles_reviewed_by", "provider_profiles", type_="foreignkey")
    for column in (
        "verification_reviewed_by_user_id",
        "verification_reviewed_at",
        "verification_status",
    ):
        if column in {item["name"] for item in sa.inspect(bind).get_columns("provider_profiles")}:
            op.drop_column("provider_profiles", column)
    user_checks = {item["name"] for item in sa.inspect(bind).get_check_constraints("users")}
    if "ck_users_role" in user_checks:
        op.drop_constraint("ck_users_role", "users", type_="check")
    if "role" in {item["name"] for item in sa.inspect(bind).get_columns("users")}:
        op.drop_column("users", "role")
