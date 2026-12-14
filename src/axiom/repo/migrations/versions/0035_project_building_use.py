"""Store the optional project building use fallback (W50-T1)."""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("building_use", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "building_use")
