"""Store clearance-zone runs and their soft and hard findings (P23/T44)."""

from sqlite3 import SQLITE_DBCONFIG_ENABLE_FKEY

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

_MODE_CONSTRAINT = "ck_clash_runs_mode"


def _rebuild_runs(*, zones: bool) -> None:
    connection = op.get_bind()
    modes = "'hard', 'clearance', 'zones'" if zones else "'hard', 'clearance'"
    if connection.dialect.name != "sqlite":
        op.drop_constraint(op.f(_MODE_CONSTRAINT), "clash_runs", type_="check")
        op.create_check_constraint(op.f(_MODE_CONSTRAINT), "clash_runs", f"mode IN ({modes})")
        if zones:
            op.add_column("clash_runs", sa.Column("zone_names", sa.JSON()))
        else:
            op.drop_column("clash_runs", "zone_names")
        return

    sqlite = connection.connection.driver_connection
    if not sqlite.in_transaction:
        connection.exec_driver_sql("BEGIN")

    runs = sa.Table("clash_runs", sa.MetaData(), autoload_with=connection)
    runs.constraints.remove(next(c for c in runs.constraints if c.name == _MODE_CONSTRAINT))
    # Keep the check inline so 0019 can still drop the mode column on downgrade.
    runs.append_column(
        sa.Column(
            "mode",
            sa.Text(),
            sa.CheckConstraint(f"mode IN ({modes})", name=_MODE_CONSTRAINT),
            nullable=False,
            server_default="hard",
        ),
        replace_existing=True,
    )

    # The table swap would cascade-delete existing clash results with foreign keys enabled.
    foreign_keys = sqlite.getconfig(SQLITE_DBCONFIG_ENABLE_FKEY)
    sqlite.setconfig(SQLITE_DBCONFIG_ENABLE_FKEY, False)
    try:
        with op.batch_alter_table("clash_runs", copy_from=runs, recreate="always") as batch:
            if zones:
                batch.add_column(sa.Column("zone_names", sa.JSON()))
            else:
                batch.drop_column("zone_names")
    finally:
        sqlite.setconfig(SQLITE_DBCONFIG_ENABLE_FKEY, foreign_keys)


def upgrade() -> None:
    _rebuild_runs(zones=True)
    op.add_column("clash_results", sa.Column("kind", sa.Text(), nullable=False, server_default="hard"))
    op.add_column("clash_results", sa.Column("reason", sa.Text()))


def downgrade() -> None:
    # Zones runs cannot satisfy the restored mode check, and their table swap runs with foreign keys off.
    op.execute("DELETE FROM clash_results WHERE run_id IN (SELECT id FROM clash_runs WHERE mode = 'zones')")
    op.execute("DELETE FROM clash_runs WHERE mode = 'zones'")
    _rebuild_runs(zones=False)
    op.drop_column("clash_results", "reason")
    op.drop_column("clash_results", "kind")
