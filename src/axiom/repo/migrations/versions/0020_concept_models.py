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
    # Dropping manifests would make existing concept models certifiable after a re-upgrade (L16).
    concepts = (
        op.get_bind()
        .exec_driver_sql(
            "SELECT count(*) FROM models"
            " WHERE coalesce(CAST(concept_manifest_json AS TEXT), 'null') != 'null'"
        )
        .scalar_one()
    )
    if concepts:
        raise RuntimeError(f"refusing to downgrade: {concepts} concept model(s) would lose their label")
    op.drop_column("models", "concept_manifest_json")
