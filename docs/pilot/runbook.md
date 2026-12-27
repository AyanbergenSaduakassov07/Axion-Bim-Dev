# Axiom BIM — Pilot Operator Runbook

Scope: self-hosted, single-node pilot deployment of Axiom BIM (SQLite + content-addressed IFC store).
Never expose the API directly to the public internet without TLS termination at a reverse proxy.

## 1. Pre-flight check

Run before starting the server or changing configuration:

```bash
uv run axiom doctor --host 0.0.0.0 --backup-dir /var/backups/axiom
```

`axiom doctor` exits non-zero if:
- `AXIOM_AUTH` is off on a non-local bind host or with non-local `AXIOM_ALLOWED_HOSTS`
- `AXIOM_PROJECT_QUOTA_MB` is `0` (unlimited)
- the backup directory does not exist or is not writable
- free disk space is less than `2 × AXIOM_MAX_UPLOAD_MB`
- `AXIOM_COPILOT_EGRESS` is enabled without `AXIOM_PILOT_COPILOT=1`

For an unsupervised pilot, keep `AXIOM_COPILOT_EGRESS=off` (default).

## 2. Startup

```bash
export AXIOM_AUTH=on
export AXIOM_DATA_DIR=/var/lib/axiom
export AXIOM_DB_URL=sqlite:////var/lib/axiom/axiom.db
export AXIOM_PROJECT_QUOTA_MB=2048
export AXIOM_MAX_UPLOAD_MB=500
export AXIOM_ALERT_WEBHOOK=https://hooks.example.internal/axiom   # optional
uv run axiom serve --host 127.0.0.1 --port 8000
```

Put a reverse proxy (nginx / Caddy / Traefik) in front for HTTPS and HSTS.

### Docker with TLS

See [deploy-tls.md](deploy-tls.md) for the hostname and certificates. In the TLS override, add `- /var/backups/axiom:/backups` under `services.api.volumes`. Provision that host directory outside the checkout on separate storage, writable by UID 10001 and readable only by authorized operators.

```bash
export AXIOM_ALLOWED_HOSTS=axiom.example.kz   # or put it in .env
DC="docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml"
$DC up -d --build          # fails if the API never becomes healthy
$DC exec api axiom user add admin
$DC exec api axiom user passwd admin
```

The override sets `AXIOM_PROJECT_QUOTA_MB` to 2048 unless the environment says otherwise.

Compose waits for both HTTP liveness and `axiom store-check` before starting web. Missing revision files fail readiness even when the API responds.

Run the backup and drill on the host with `uv` installed. Use the same host directory as the mount above.

```bash
archive="axiom-$(date -u +%Y%m%dT%H%M%SZ).tar.gz" &&
  $DC exec -T api axiom backup "/backups/$archive" --keep 14 &&
  scripts/restore_drill.sh "/var/backups/axiom/$archive"
```

## 3. Monitoring

- Liveness (unauthenticated, no data): `GET /api/v1/livez` → `{"status": "ok"}`
- Health (authenticated): `GET /api/v1/health` → includes `store_missing`, `job_errors`, `job_timeouts`
- Job failures: when `AXIOM_ALERT_WEBHOOK` is set, Axiom sends a best-effort `POST` with `{"job_id": ..., "status": "error"}` once per failed or orphaned job.

## 4. Backups, rotation, and restore drill

Run daily (cron / systemd timer) to keep the latest 14 archives:

```bash
uv run axiom backup /var/backups/axiom/axiom-$(date +%F).tar.gz --keep 14
```

Verify recoverability weekly with the scripted restore drill (restores into a temporary directory, runs `axiom store-check --full` against the restored database and IFC directory, checks SQLite with `PRAGMA integrity_check`, and cleans up):

```bash
scripts/restore_drill.sh /var/backups/axiom/axiom-$(date +%F).tar.gz
```

Check stored IFC blob integrity without restoring:

```bash
uv run axiom store-check --full
```

### Per-user limits

| Variable | Default | Effect |
|---|---|---|
| `AXIOM_MAX_USER_JOBS` | `3` | Queued plus running jobs one signed-in user may hold. More gets `429 queue_full`. `0` disables the cap. An identical waiting job for the same revision is reused, not queued twice. |
| `AXIOM_MAX_USER_UPLOADS_PER_HOUR` | `60` | Uploads one user may start per hour. More gets `429 upload_rate_limited`. `0` disables. |
| `AXIOM_TOKEN_MAX_DAYS` | `90` | Default and maximum lifetime of personal API tokens. A password change revokes all of the user's API tokens. Legacy API tokens older than 90 days expire at the startup backfill. |

Failed or refused uploads leave no blob on disk, and queued uploads count toward `AXIOM_PROJECT_QUOTA_MB` until their job ends. `.ifczip` uploads are unpacked (one `.ifc`, at most 16 entries, 100x expansion, `AXIOM_MAX_UPLOAD_MB` uncompressed).

## 5. Limitations and disclaimers

- Axiom checks **information quality** in IFC files, not structural safety or legal code compliance.
- SHA-256 digests on evidence manifests and acceptance certificates are **integrity hashes, not ЭЦП** (electronic digital signatures).
- Kazakhstan norm checks (`standards/kz/norm-register.yaml`) are **draft, not verified by a KZ specialist**, and run in advisory mode only.
- See [scope.ru.md](scope.ru.md) (Russian) and [scope.kk.md](scope.kk.md) (Kazakh, machine-drafted, pending native review) for the scope and non-goals page.

### PostgreSQL (schema only, not a supported runtime yet)

SQLite is the supported database. The migration chain runs on a fresh PostgreSQL 16 database, up and down:

```bash
uv sync --extra postgres
AXIOM_TEST_PG_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres uv run --extra postgres pytest tests/test_migrations_postgres.py
```

The test creates its own `axiom_test_*` databases and leaves them, so use a throwaway server.

Do not run a pilot on PostgreSQL yet: `repo/auth.py`, `repo/projects.py`, `repo/issues.py` and `repo/clash.py` use the SQLite-only upsert. There is no SQLite-to-PostgreSQL data move.
