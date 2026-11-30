"""Persist comparison identity suggestions and decisions."""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "identity_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "comparison_id", sa.Integer(), sa.ForeignKey("comparisons.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("base_global_id", sa.String(22), nullable=False),
        sa.Column("head_global_id", sa.String(22), nullable=False),
        sa.Column("ifc_class", sa.String(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reasons_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="suggested"),
        sa.Column("decided_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('suggested', 'confirmed', 'rejected')", name="ck_identity_matches_status"
        ),
        sa.UniqueConstraint("comparison_id", "base_global_id"),
    )
    op.create_index("ix_identity_matches_comparison_id", "identity_matches", ["comparison_id"])


def downgrade() -> None:
    op.drop_table("identity_matches")
