"""Gate blocks on `high` and above by default (D-63).

A project moves from `critical` to `high` only when nobody can have chosen its policy: every field still at
the old default, the request log already recording when it was created, and no gate-policy write in the log.
Stage rows (`gate_policies`) exist only when someone set them, so they are never touched.

The column is swapped with plain ALTER TABLE: a SQLite batch rebuild drops `projects`, and with foreign keys
on that cascade-deletes every model, revision and member.
"""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def _set_server_default(value: str) -> None:
    op.add_column("projects", sa.Column("severity_new", sa.String(), nullable=False, server_default=value))
    op.execute("UPDATE projects SET severity_new = gate_block_severity")
    op.drop_column("projects", "gate_block_severity")
    op.alter_column("projects", "severity_new", new_column_name="gate_block_severity")


def upgrade() -> None:
    _set_server_default("high")
    projects = sa.table(
        "projects",
        sa.column("id", sa.Integer),
        sa.column("created_at", sa.DateTime),
        sa.column("gate_min_score", sa.Float),
        sa.column("gate_block_severity", sa.String),
        sa.column("gate_require_ids", sa.Boolean),
    )
    log = sa.table(
        "audit_log",
        sa.column("at", sa.DateTime),
        sa.column("method", sa.Text),
        sa.column("path", sa.Text),
        sa.column("status", sa.Integer),
    )
    policy_path = sa.literal("%/projects/") + sa.cast(projects.c.id, sa.String) + "/gate-policy"
    op.execute(
        projects.update()
        .where(
            projects.c.gate_block_severity == "critical",
            projects.c.gate_min_score == 80,
            projects.c.gate_require_ids == sa.true(),
            projects.c.created_at >= sa.select(sa.func.min(log.c.at)).scalar_subquery(),
            ~sa.exists().where(log.c.method == "PUT", log.c.status < 300, log.c.path.like(policy_path)),
        )
        .values(gate_block_severity="high")
    )


def downgrade() -> None:
    _set_server_default("critical")  # stored values stay: a `high` row cannot be told from a chosen one
