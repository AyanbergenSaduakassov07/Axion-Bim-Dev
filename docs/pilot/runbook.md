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

## 3. Monitoring

- Liveness (unauthenticated, no data): `GET /api/v1/livez` → `{"status": "ok"}`
- Health (authenticated): `GET /api/v1/health` → includes `store_missing`, `job_errors`, `job_timeouts`
- Job failures: when `AXIOM_ALERT_WEBHOOK` is set, Axiom sends a best-effort `POST` with `{"job_id": ..., "status": "error"}` once per failed or orphaned job.

## 4. Backups, rotation, and restore drill

Run daily (cron / systemd timer) to keep the latest 14 archives:

```bash
uv run axiom backup /var/backups/axiom/axiom-$(date +%F).tar.gz --keep 14
```

Verify recoverability weekly with the scripted restore drill (restores into a temporary directory, runs `PRAGMA integrity_check`, and cleans up):

```bash
scripts/restore_drill.sh /var/backups/axiom/axiom-$(date +%F).tar.gz
```

Check stored IFC blob integrity without restoring:

```bash
uv run axiom store-check --full
```

## 5. Limitations and disclaimers

- Axiom checks **information quality** in IFC files, not structural safety or legal code compliance.
- SHA-256 digests on evidence manifests and acceptance certificates are **integrity hashes, not ЭЦП** (electronic digital signatures).
- Kazakhstan norm checks (`standards/kz/norm-register.yaml`) are **draft, not verified by a KZ specialist**, and run in advisory mode only.
- See [scope.ru.md](scope.ru.md) (Russian) and [scope.kk.md](scope.kk.md) (Kazakh, machine-drafted, pending native review) for the scope and non-goals page.
