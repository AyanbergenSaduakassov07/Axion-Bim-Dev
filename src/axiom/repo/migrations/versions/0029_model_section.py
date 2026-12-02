"""Project section tags and customer-required sections (P23/T37)."""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("models", sa.Column("section", sa.Text(), nullable=True))
    op.add_column("projects", sa.Column("required_sections", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("projects", "required_sections")
    op.drop_column("models", "section")
