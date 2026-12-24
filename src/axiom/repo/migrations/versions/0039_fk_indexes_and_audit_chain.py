"""Index foreign keys and establish a hash chain for the audit log."""

import sqlalchemy as sa
from alembic import op

from axiom.repo.audit_chain import entry_digest

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

_FK_INDEXES = (
    ("audit_log", "user_id"),
    ("calculations", "created_by"),
    ("calculations", "checked_by"),
    ("calculations", "approved_by"),
    ("clash_results", "a_revision_id"),
    ("clash_results", "b_revision_id"),
    ("clash_statuses", "updated_by"),
    ("comparisons", "base_audit_run_id"),
    ("comparisons", "head_audit_run_id"),
    ("edit_actions", "base_revision_id"),
    ("edit_actions", "result_revision_id"),
    ("edit_actions", "audit_run_id"),
    ("edit_actions", "comparison_id"),
    ("edit_actions", "undo_of"),
    ("identity_matches", "decided_by"),
    ("invites", "created_by"),
    ("invites", "used_by"),
    ("project_pages", "created_by"),
    ("project_pages", "updated_by"),
)


def upgrade() -> None:
    for table, column in _FK_INDEXES:
        op.create_index(f"ix_{table}_{column}", table, [column])
    op.add_column("audit_log", sa.Column("previous_hash", sa.CHAR(64)))
    op.add_column("audit_log", sa.Column("entry_hash", sa.CHAR(64)))
    conn = op.get_bind()
    log = sa.Table("audit_log", sa.MetaData(), autoload_with=conn)
    previous = None
    for entry in conn.execute(sa.select(log).order_by(log.c.id)).mappings():
        digest = entry_digest(entry, previous)
        conn.execute(
            log.update().where(log.c.id == entry["id"]).values(previous_hash=previous, entry_hash=digest)
        )
        previous = digest


def downgrade() -> None:
    op.drop_column("audit_log", "entry_hash")
    op.drop_column("audit_log", "previous_hash")
    for table, column in reversed(_FK_INDEXES):
        op.drop_index(f"ix_{table}_{column}", table_name=table)
