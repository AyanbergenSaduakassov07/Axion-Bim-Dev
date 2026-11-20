"""Add clash runs and their results (P18 R4)."""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clash_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tolerance_m", sa.Float(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("revision_ids", sa.JSON(), nullable=False),
        sa.Column("engine", sa.Text(), nullable=False),
        sa.Column("duration_s", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_clash_runs"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_clash_runs_project_id_projects", ondelete="CASCADE"
        ),
        sa.CheckConstraint("status IN ('done', 'not_evaluated', 'error')", name="ck_clash_runs_status"),
    )
    op.create_index("ix_clash_runs_project_id", "clash_runs", ["project_id"])
    op.create_table(
        "clash_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("a_revision_id", sa.Integer(), nullable=False),
        sa.Column("a_global_id", sa.String(22), nullable=False),
        sa.Column("a_ifc_class", sa.Text(), nullable=False),
        sa.Column("b_revision_id", sa.Integer(), nullable=False),
        sa.Column("b_global_id", sa.String(22), nullable=False),
        sa.Column("b_ifc_class", sa.Text(), nullable=False),
        sa.Column("depth_m", sa.Float(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("z", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_clash_results"),
        sa.ForeignKeyConstraint(
            ["run_id"], ["clash_runs.id"], name="fk_clash_results_run_id_clash_runs", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["a_revision_id"],
            ["revisions.id"],
            name="fk_clash_results_a_revision_id_revisions",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["b_revision_id"],
            ["revisions.id"],
            name="fk_clash_results_b_revision_id_revisions",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_clash_results_run_id", "clash_results", ["run_id"])


def downgrade() -> None:
    op.drop_table("clash_results")
    op.drop_table("clash_runs")
