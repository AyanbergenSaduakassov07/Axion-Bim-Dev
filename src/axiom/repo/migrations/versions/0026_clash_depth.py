"""Clash depth (P23/T10): class selections of a run and the insulation offset of each result."""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clash_runs", sa.Column("a_classes", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("clash_runs", sa.Column("b_classes", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("clash_results", sa.Column("inflated_by_m", sa.Float(), nullable=False, server_default="0"))
    op.add_column("clash_results", sa.Column("insulation", sa.Text(), nullable=False, server_default="none"))


def downgrade() -> None:
    op.drop_column("clash_results", "insulation")
    op.drop_column("clash_results", "inflated_by_m")
    op.drop_column("clash_runs", "b_classes")
    op.drop_column("clash_runs", "a_classes")
