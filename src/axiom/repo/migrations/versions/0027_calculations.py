"""Project calculation register and attachments (P24/T2)."""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calculations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("discipline", sa.String(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("clause", sa.Text(), nullable=False),
        sa.Column("clause_source", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("element_global_ids", sa.JSON(), nullable=False),
        sa.Column("results_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("checked_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True)),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "discipline IN ('structural', 'geotechnical', 'mep', 'civil', 'other')",
            name="ck_calculations_discipline",
        ),
        sa.CheckConstraint(
            "clause_source IN ('engineer_entered', 'pending_source')", name="ck_calculations_clause_source"
        ),
        sa.CheckConstraint("status IN ('draft', 'checked', 'approved')", name="ck_calculations_status"),
    )
    op.create_index("ix_calculations_project_id", "calculations", ["project_id"])
    op.create_table(
        "calculation_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "calculation_id",
            sa.Integer(),
            sa.ForeignKey("calculations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_calculation_files_calculation_id", "calculation_files", ["calculation_id"])


def downgrade() -> None:
    op.drop_table("calculation_files")
    op.drop_table("calculations")
