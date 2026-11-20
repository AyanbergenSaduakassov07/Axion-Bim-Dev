"""Mark generated concept models with their brief manifest (P19/R7 C2)."""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("models", sa.Column("concept_manifest_json", sa.JSON()))


def downgrade() -> None:
    op.drop_column("models", "concept_manifest_json")
