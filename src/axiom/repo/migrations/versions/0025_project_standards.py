"""Project standards pack selection: jurisdiction and object type (P23/T6)."""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("jurisdiction", sa.String(), nullable=True))
    op.add_column("projects", sa.Column("object_type", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "object_type")
    op.drop_column("projects", "jurisdiction")
