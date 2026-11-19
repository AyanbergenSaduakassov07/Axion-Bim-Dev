"""P17 controlled edits: append-only edit action history."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "edit_actions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("model_id", sa.Integer(), nullable=False),
        sa.Column("base_revision_id", sa.Integer(), nullable=False),
        sa.Column("base_file_sha256", sa.String(length=64), nullable=False),
        sa.Column("op_json", sa.JSON(), nullable=False),
        sa.Column("preview_json", sa.JSON(), nullable=False),
        sa.Column("preview_digest", sa.String(length=64), nullable=False),
        sa.Column("proposed_by", sa.String(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result_revision_id", sa.Integer(), nullable=True),
        sa.Column("audit_run_id", sa.Integer(), nullable=True),
        sa.Column("comparison_id", sa.Integer(), nullable=True),
        sa.Column("undo_of", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["model_id"], ["models.id"], name="fk_edit_actions_model_id_models", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["base_revision_id"], ["revisions.id"], name="fk_edit_actions_base_revision_id_revisions"
        ),
        sa.ForeignKeyConstraint(
            ["result_revision_id"], ["revisions.id"], name="fk_edit_actions_result_revision_id_revisions"
        ),
        sa.ForeignKeyConstraint(
            ["audit_run_id"], ["audit_runs.id"], name="fk_edit_actions_audit_run_id_audit_runs"
        ),
        sa.ForeignKeyConstraint(
            ["comparison_id"], ["comparisons.id"], name="fk_edit_actions_comparison_id_comparisons"
        ),
        sa.ForeignKeyConstraint(
            ["undo_of"], ["edit_actions.id"], name="fk_edit_actions_undo_of_edit_actions"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_edit_actions"),
    )
    op.create_index("ix_edit_actions_model_id", "edit_actions", ["model_id"])


def downgrade() -> None:
    op.drop_index("ix_edit_actions_model_id", table_name="edit_actions")
    op.drop_table("edit_actions")
