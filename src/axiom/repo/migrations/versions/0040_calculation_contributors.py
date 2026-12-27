"""Record everyone who contributed to a calculation, so none of them can review it."""

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "calculations",
        sa.Column("contributor_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    table = sa.table(
        "calculations",
        sa.column("id", sa.Integer),
        sa.column("created_by", sa.Integer),
        sa.column("contributor_ids", sa.JSON),
    )
    conn = op.get_bind()
    # Only the author is known for existing rows.
    for row in conn.execute(sa.select(table).where(table.c.created_by.is_not(None))).all():
        conn.execute(table.update().where(table.c.id == row.id).values(contributor_ids=[row.created_by]))


def downgrade() -> None:
    op.drop_column("calculations", "contributor_ids")
