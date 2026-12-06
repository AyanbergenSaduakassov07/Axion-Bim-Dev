"""Store element system names on clash results (P23/T60)."""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clash_results", sa.Column("a_system", sa.Text(), nullable=True))
    op.add_column("clash_results", sa.Column("b_system", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("clash_results", "b_system")
    op.drop_column("clash_results", "a_system")
