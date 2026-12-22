"""Add users, revocable sessions, ownership, and attributable audit events.

Revision ID: 0004_auth_and_ownership
Revises: 0003_investigation_execution
Create Date: 2026-12-15
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_auth_and_ownership"
down_revision: Union[str, None] = "0003_investigation_execution"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column(
            "role",
            sa.Enum("admin", "engineer", "viewer", name="userrole", native_enum=False),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'engineer', 'viewer')", name="userrole"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_users_email", "users", ["email"], unique=True)

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_auth_sessions_user_expires", "auth_sessions", ["user_id", "expires_at"])

    with op.batch_alter_table("incidents") as batch:
        batch.add_column(sa.Column("created_by", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_incidents_created_by_users",
            "users",
            ["created_by"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("investigations") as batch:
        batch.add_column(sa.Column("requested_by", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_investigations_requested_by_users",
            "users",
            ["requested_by"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("uploaded_by", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_documents_uploaded_by_users",
            "users",
            ["uploaded_by"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("audit_logs") as batch:
        batch.add_column(sa.Column("actor_id", sa.Uuid(), nullable=True))
        batch.add_column(
            sa.Column("outcome", sa.String(length=20), server_default="success", nullable=False)
        )
        batch.create_foreign_key(
            "fk_audit_logs_actor_id_users",
            "users",
            ["actor_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("audit_logs") as batch:
        batch.drop_constraint("fk_audit_logs_actor_id_users", type_="foreignkey")
        batch.drop_column("outcome")
        batch.drop_column("actor_id")

    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("fk_documents_uploaded_by_users", type_="foreignkey")
        batch.drop_column("uploaded_by")

    with op.batch_alter_table("incidents") as batch:
        batch.drop_constraint("fk_incidents_created_by_users", type_="foreignkey")
        batch.drop_column("created_by")

    with op.batch_alter_table("investigations") as batch:
        batch.drop_constraint("fk_investigations_requested_by_users", type_="foreignkey")
        batch.drop_column("requested_by")

    op.drop_index("ix_auth_sessions_user_expires", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("uq_users_email", table_name="users")
    op.drop_table("users")
