"""Add clearance runs and distances to clash storage (P18b C1)."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "clash_runs",
        sa.Column(
            "mode",
            sa.Text(),
            sa.CheckConstraint("mode IN ('hard', 'clearance')", name="ck_clash_runs_mode"),
            nullable=False,
            server_default="hard",
        ),
    )
    op.add_column("clash_runs", sa.Column("clearance_m", sa.Float()))
    op.add_column("clash_results", sa.Column("distance_m", sa.Float()))


def downgrade() -> None:
    op.drop_column("clash_results", "distance_m")
    op.drop_column("clash_runs", "clearance_m")
    op.drop_column("clash_runs", "mode")
