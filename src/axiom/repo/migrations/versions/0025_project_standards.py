"""Project standards pack selection: jurisdiction and object type (P23/T6)."""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("jurisdiction", sa.String(), nullable=True))
        batch.add_column(sa.Column("object_type", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("object_type")
        batch.drop_column("jurisdiction")
