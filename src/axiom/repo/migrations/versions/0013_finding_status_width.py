"""finding status fits insufficient_data (17 chars; P15 Task 2)

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-16 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("findings") as batch:
        batch.alter_column("status", type_=sa.String(24), existing_type=sa.String(16), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("findings") as batch:
        batch.alter_column("status", type_=sa.String(16), existing_type=sa.String(24), nullable=False)
