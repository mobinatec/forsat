"""Merge the independent admin-auth and provider-onboarding migration heads."""

revision = "0011_merge_auth_onboarding_heads"
down_revision = ("0010_admin_email_auth", "0010_provider_onboarding_drafts")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
