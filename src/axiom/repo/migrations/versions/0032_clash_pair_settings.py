"""Store model-pair clash thresholds (P23/T55)."""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clash_runs", sa.Column("pair_settings", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    op.drop_column("clash_runs", "pair_settings")
