#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: $0 ARCHIVE.tar.gz" >&2
  exit 2
fi

ARCHIVE="$1"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/axiom-restore-drill.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT

uv run axiom restore "$ARCHIVE" --data-dir "$TMP_DIR"
AXIOM_DATA_DIR="$TMP_DIR" AXIOM_DB_URL="sqlite:///$TMP_DIR/axiom.db" uv run axiom store-check --full
python3 - "$TMP_DIR/axiom.db" <<'PY'
import sqlite3
import sys

db_path = sys.argv[1]
conn = sqlite3.connect(db_path)
try:
    check = conn.execute("PRAGMA integrity_check").fetchone()
    if check != ("ok",):
        raise SystemExit(f"integrity_check failed: {check}")
    head = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    projects = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    print(f"restore drill ok: alembic={head[0] if head else None} projects={projects}")
finally:
    conn.close()
PY
