"""Store optional ISO 19650 suitability and revision codes (P23/T63)."""

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("revisions", sa.Column("suitability", sa.Text(), nullable=True))
    op.add_column("revisions", sa.Column("revision_code", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("revisions", "revision_code")
    op.drop_column("revisions", "suitability")
