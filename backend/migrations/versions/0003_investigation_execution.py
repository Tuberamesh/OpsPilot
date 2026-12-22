"""Persist investigation execution, reports, and synthetic database evidence.

Revision ID: 0003_investigation_execution
Revises: 0002_knowledge_documents
Create Date: 2026-12-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_investigation_execution"
down_revision: Union[str, None] = "0002_knowledge_documents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("investigations") as batch:
        batch.drop_constraint("investigationstatus", type_="check")
        batch.create_check_constraint(
            "investigationstatus",
            "status IN ('queued', 'running', 'completed', 'partial', 'failed')",
        )
        batch.add_column(sa.Column("current_stage", sa.String(length=80), nullable=True))
        batch.add_column(
            sa.Column(
                "stage_status",
                sa.JSON(),
                server_default=sa.text("'{}'"),
                nullable=False,
            )
        )
        batch.add_column(sa.Column("error", sa.Text(), nullable=True))
        batch.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            )
        )

    op.create_index(
        "uq_investigations_active_incident",
        "investigations",
        ["incident_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
        sqlite_where=sa.text("status IN ('queued', 'running')"),
    )

    op.create_table(
        "investigation_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("investigation_id", sa.Uuid(), nullable=False),
        sa.Column("schema_version", sa.String(length=20), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["investigation_id"], ["investigations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("investigation_id"),
    )

    op.create_table(
        "investigation_demo_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scenario_key", sa.String(length=80), nullable=False),
        sa.Column("service", sa.String(length=120), nullable=False),
        sa.Column("record_type", sa.String(length=80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scenario_key",
            "service",
            "record_type",
            name="uq_investigation_demo_scenario_service_type",
        ),
    )
    op.create_index(
        "ix_investigation_demo_service_observed",
        "investigation_demo_records",
        ["service", "observed_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_investigation_demo_service_observed", table_name="investigation_demo_records")
    op.drop_table("investigation_demo_records")
    op.drop_table("investigation_reports")
    op.drop_index("uq_investigations_active_incident", table_name="investigations")

    with op.batch_alter_table("investigations") as batch:
        batch.drop_constraint("investigationstatus", type_="check")

    op.execute(
        "UPDATE investigations SET status = 'failed' WHERE status = 'partial'"
    )

    with op.batch_alter_table("investigations") as batch:
        batch.create_check_constraint(
            "investigationstatus",
            "status IN ('queued', 'running', 'completed', 'failed')",
        )
        batch.drop_column("updated_at")
        batch.drop_column("error")
        batch.drop_column("stage_status")
        batch.drop_column("current_stage")
