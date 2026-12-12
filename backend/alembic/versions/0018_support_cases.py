"""Add customer/provider support cases and conversation messages."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0018_support_cases"
down_revision = "0017_provider_verify_guard"
branch_labels = None
depends_on = None


def _ensure_index(table: str, name: str, columns: list[str]) -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {item["name"] for item in inspector.get_indexes(table)}
    if name not in existing:
        op.create_index(name, table, columns)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("support_cases"):
        op.create_table(
            "support_cases",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("subject", sa.String(length=180), nullable=False),
            sa.Column("category", sa.String(length=40), nullable=False),
            sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
            sa.Column("priority", sa.String(length=20), server_default="normal", nullable=False),
            sa.Column("assigned_to_user_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("status IN ('open', 'in_progress', 'resolved', 'closed')", name="ck_support_cases_status"),
            sa.CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_support_cases_priority"),
            sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    _ensure_index("support_cases", "ix_support_cases_created_by_user_id", ["created_by_user_id"])
    _ensure_index("support_cases", "ix_support_cases_order_id", ["order_id"])
    _ensure_index("support_cases", "ix_support_cases_assigned_to_user_id", ["assigned_to_user_id"])

    inspector = sa.inspect(bind)
    if not inspector.has_table("support_messages"):
        op.create_table(
            "support_messages",
            sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("author_user_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("is_internal", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["case_id"], ["support_cases.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["author_user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    _ensure_index("support_messages", "ix_support_messages_case_id", ["case_id"])
    _ensure_index("support_messages", "ix_support_messages_author_user_id", ["author_user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("support_messages"):
        indexes = {item["name"] for item in inspector.get_indexes("support_messages")}
        for name in ("ix_support_messages_author_user_id", "ix_support_messages_case_id"):
            if name in indexes:
                op.drop_index(name, table_name="support_messages")
        op.drop_table("support_messages")
    inspector = sa.inspect(bind)
    if inspector.has_table("support_cases"):
        indexes = {item["name"] for item in inspector.get_indexes("support_cases")}
        for name in ("ix_support_cases_assigned_to_user_id", "ix_support_cases_order_id", "ix_support_cases_created_by_user_id"):
            if name in indexes:
                op.drop_index(name, table_name="support_cases")
        op.drop_table("support_cases")
