"""Store door and window approach clash runs (P23/T50)."""

from sqlite3 import SQLITE_DBCONFIG_ENABLE_FKEY

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

_MODE_CONSTRAINT = "ck_clash_runs_mode"


def _rebuild_runs(*, openings: bool) -> None:
    connection = op.get_bind()
    modes = "'hard', 'clearance', 'zones', 'openings'" if openings else "'hard', 'clearance', 'zones'"
    if connection.dialect.name != "sqlite":
        op.drop_constraint(op.f(_MODE_CONSTRAINT), "clash_runs", type_="check")
        op.create_check_constraint(op.f(_MODE_CONSTRAINT), "clash_runs", f"mode IN ({modes})")
        return

    sqlite = connection.connection.driver_connection
    if not sqlite.in_transaction:
        connection.exec_driver_sql("BEGIN")

    runs = sa.Table("clash_runs", sa.MetaData(), autoload_with=connection)
    runs.constraints.remove(next(c for c in runs.constraints if c.name == _MODE_CONSTRAINT))
    # Keep this inline for 0019's mode column downgrade.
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

    foreign_keys = sqlite.getconfig(SQLITE_DBCONFIG_ENABLE_FKEY)
    sqlite.setconfig(SQLITE_DBCONFIG_ENABLE_FKEY, False)
    try:
        with op.batch_alter_table("clash_runs", copy_from=runs, recreate="always"):
            pass
    finally:
        sqlite.setconfig(SQLITE_DBCONFIG_ENABLE_FKEY, foreign_keys)


def upgrade() -> None:
    _rebuild_runs(openings=True)


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text("DELETE FROM clash_results WHERE run_id IN (SELECT id FROM clash_runs WHERE mode = :mode)"),
        {"mode": "openings"},
    )
    connection.execute(sa.text("DELETE FROM clash_runs WHERE mode = :mode"), {"mode": "openings"})
    _rebuild_runs(openings=False)
