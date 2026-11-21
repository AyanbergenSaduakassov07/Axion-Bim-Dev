"""Persist clash triage inputs, result identity and project approvals (P20/C1a)."""

from itertools import combinations

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

RUN_COLUMNS = (
    sa.Column("model_pairs", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("ignore_rules", sa.JSON(), nullable=False, server_default="[]"),
    sa.Column("ignored_count", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("skipped", sa.JSON(), nullable=False, server_default="[]"),
)
RESULT_COLUMNS = (
    sa.Column("clash_key", sa.Text(), nullable=False, server_default=""),
    sa.Column("a_storey", sa.Text()),
    sa.Column("b_storey", sa.Text()),
)
KEY_INDEX = "ix_clash_results_run_id_clash_key"


def _backfill(conn: sa.Connection) -> None:
    revisions = sa.table("revisions", sa.column("id"), sa.column("model_id"))
    results = sa.table(
        "clash_results",
        *(
            sa.column(c)
            for c in ("a_revision_id", "b_revision_id", "a_global_id", "b_global_id", "clash_key")
        ),
    )
    a, b = revisions.alias("a"), revisions.alias("b")
    left = sa.cast(a.c.model_id, sa.Text) + ":" + results.c.a_global_id
    right = sa.cast(b.c.model_id, sa.Text) + ":" + results.c.b_global_id
    left_first = sa.tuple_(a.c.model_id, results.c.a_global_id) <= sa.tuple_(
        b.c.model_id, results.c.b_global_id
    )
    conn.execute(
        results.update()
        .where(a.c.id == results.c.a_revision_id, b.c.id == results.c.b_revision_id)
        .values(clash_key=sa.case((left_first, left + "|" + right), else_=right + "|" + left))
    )

    runs = sa.table(
        "clash_runs",
        sa.column("id"),
        sa.column("status"),
        sa.column("revision_ids", sa.JSON()),
        sa.column("model_pairs", sa.JSON()),
    )
    model_ids = {r.id: r.model_id for r in conn.execute(sa.select(revisions))}
    done_runs = conn.execute(sa.select(runs.c.id, runs.c.revision_ids).where(runs.c.status == "done"))
    for run in done_runs.all():
        models = sorted({model_ids[r] for r in run.revision_ids if r in model_ids})
        conn.execute(
            runs.update().where(runs.c.id == run.id).values(model_pairs=list(combinations(models, 2)))
        )


def upgrade() -> None:
    for column in RUN_COLUMNS:
        op.add_column("clash_runs", column)
    for column in RESULT_COLUMNS:
        op.add_column("clash_results", column)
    _backfill(op.get_bind())
    op.create_index(KEY_INDEX, "clash_results", ["run_id", "clash_key"])
    op.create_table(
        "clash_statuses",
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("clash_key", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_by", sa.Integer()),
        sa.PrimaryKeyConstraint("project_id", "clash_key", name="pk_clash_statuses"),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name="fk_clash_statuses_project_id_projects", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name="fk_clash_statuses_updated_by_users", ondelete="SET NULL"
        ),
        sa.CheckConstraint("status = 'approved'", name="ck_clash_statuses_status"),
    )


def downgrade() -> None:
    op.drop_table("clash_statuses")
    op.drop_index(KEY_INDEX, table_name="clash_results")
    for column in reversed(RESULT_COLUMNS):
        op.drop_column("clash_results", column.name)
    for column in reversed(RUN_COLUMNS):
        op.drop_column("clash_runs", column.name)
