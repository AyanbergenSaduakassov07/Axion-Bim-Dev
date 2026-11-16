"""Record element shape representation identifiers; NULL preserves legacy unknowns."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("elements") as batch:
        batch.add_column(sa.Column("representation_identifiers", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("elements") as batch:
        batch.drop_column("representation_identifiers")
