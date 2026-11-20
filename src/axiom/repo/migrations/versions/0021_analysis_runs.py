"""Add bounded beam analysis runs (P19/R6 C2)."""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("ifc_sha256", sa.String(64), nullable=False),
        sa.Column("beam_global_id", sa.String(22), nullable=False),
        sa.Column("beam_step_id", sa.Integer()),
        sa.Column("method_version", sa.Text(), nullable=False),
        sa.Column("inputs_json", sa.JSON(), nullable=False),
        sa.Column("geometry_json", sa.JSON()),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("missing_json", sa.JSON(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("result_json", sa.JSON()),
        sa.PrimaryKeyConstraint("id", name="pk_analysis_runs"),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["revisions.id"],
            name="fk_analysis_runs_revision_id_revisions",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "outcome IN ('done', 'insufficient_data', 'rejected')", name="ck_analysis_runs_outcome"
        ),
    )
    op.create_index("ix_analysis_runs_revision_id", "analysis_runs", ["revision_id"])


def downgrade() -> None:
    op.drop_index("ix_analysis_runs_revision_id", table_name="analysis_runs")
    op.drop_table("analysis_runs")
