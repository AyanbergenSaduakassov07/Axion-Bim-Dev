"""Give the two revisions unique constraints distinct names."""

from collections.abc import Sequence
from sqlite3 import SQLITE_DBCONFIG_ENABLE_FKEY

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Schema at 0015. The unique constraints are supplied separately for each direction.
_REVISIONS = sa.Table(
    "revisions",
    sa.MetaData(),
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("model_id", sa.Integer(), nullable=False),
    sa.Column("seq", sa.Integer(), nullable=False),
    sa.Column("file_sha256", sa.String(64), nullable=False),
    sa.Column("file_size", sa.Integer(), nullable=False),
    sa.Column("schema_name", sa.String(), nullable=False),
    sa.Column("length_scale", sa.Float(), nullable=False),
    sa.Column("status", sa.String(), nullable=False),
    sa.Column("metadata_json", sa.JSON(), nullable=False),
    sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.text("(CURRENT_TIMESTAMP)"),
        nullable=False,
    ),
    sa.Column("stage", sa.String(), nullable=True),
    sa.PrimaryKeyConstraint("id", name="pk_revisions"),
    sa.ForeignKeyConstraint(
        ["model_id"], ["models.id"], name="fk_revisions_model_id_models", ondelete="CASCADE"
    ),
    sa.Index("ix_revisions_model_id", "model_id"),
)


def _rebuild(hash_name: str, seq_name: str) -> None:
    connection = op.get_bind()
    if connection.dialect.name != "sqlite":
        return  # 0001 already used the distinct names there
    sqlite_connection = connection.connection.driver_connection
    if not sqlite_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")

    # PRAGMA foreign_keys is a no-op during a transaction. Disable cascades for the table swap.
    foreign_keys = sqlite_connection.getconfig(SQLITE_DBCONFIG_ENABLE_FKEY)
    sqlite_connection.setconfig(SQLITE_DBCONFIG_ENABLE_FKEY, False)
    try:
        # table_args preserves both legacy constraints on downgrade despite their shared name.
        with op.batch_alter_table(
            "revisions",
            recreate="always",
            copy_from=_REVISIONS,
            table_args=(
                sa.UniqueConstraint("model_id", "file_sha256", name=hash_name),
                sa.UniqueConstraint("model_id", "seq", name=seq_name),
            ),
        ):
            pass
    finally:
        sqlite_connection.setconfig(SQLITE_DBCONFIG_ENABLE_FKEY, foreign_keys)


def upgrade() -> None:
    _rebuild("uq_revisions_model_id_file_sha256", "uq_revisions_model_id_seq")


def downgrade() -> None:
    _rebuild("uq_revisions_model_id", "uq_revisions_model_id")
