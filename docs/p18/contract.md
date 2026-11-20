# P18 contract — spatial coordination and secure team deployment (first slice)

Frozen 2026-11-20 by Claude (lead). Changes need lead approval and a dated note here.

Amendment 2026-11-20 (lead): there is no `/health` route. With auth on, every `/api/v1` route needs a
token; only FastAPI's `/docs` and `/openapi.json` stay public (schema, no data).

Source: `prompts/P18-coordination-deployment.md`, `prompts/AGENT_ORCHESTRATION.md` (P18 row).

## Outcome

Two separate, separately reviewed deliverables:

- **R5 — team security.** A small team can run one Axiom server. Every API request is tied to a
  person (bearer token), every project-scoped data or tool path checks that person's project role, every
  write and every denial is in an append-only audit log, the server can be backed up and restored, uploads
  respect a per-project storage quota, and job workers stay inside resource limits and survive crashes.
- **R4 — clash detection.** Hard clashes between the models of one project, measured against labelled
  fixtures (false positives and false negatives counted per engine), stored with element evidence, and
  exported as BCF topics whose viewpoint selects both elements and looks at the clash point.

R5 lands before R4 is exposed through the API: the clash routes are born authorized.

Non-goals (named so they are not built by accident): passwords, sessions/cookies, SSO/OIDC, email
invites, organisation-level policies, per-element permissions, soft clashes / clearance rules, clash
grouping and assignment workflow, clash status tracking across runs, IFC2X3 geometry quirks beyond what
IfcOpenShell handles, distributed job queues, Postgres migration, multi-node deployment, encryption at
rest, live BCF server (BCF-API).

## Lead decisions recorded for this slice (owner may override; see §9)

| # | Decision | Reason |
|---|---|---|
| L1 | Credentials are opaque bearer tokens `axm_<43 url-safe chars>`; only their SHA-256 is stored. | No password storage; header auth has no CSRF exposure. |
| L2 | Roles per project: `viewer` < `editor` < `owner`. | Smallest set that separates reading, changing and approving. |
| L3 | Non-member access to a project resource answers **404**, a member with too low a role **403**, a missing/invalid/revoked token **401**. | Do not leak which projects exist. |
| L4 | `AXIOM_AUTH=off` (default) keeps local single-user mode, but the app **refuses to start** when auth is off and `AXIOM_ALLOWED_HOSTS` contains any host other than `localhost`, `127.0.0.1`, `::1`, `testserver`. | Fail closed: a network deployment cannot run unauthenticated by accident. |
| L5 | Clash target workflow: hard clashes between the latest revision of every model in one project. | Prompt: "select one target workflow". |
| L6 | Coordinates: IFC world coordinates as tessellated by IfcOpenShell (`use-world-coords`), SI metres. Models are clashed together only when the project coordination check `georeferencing` is not `fail`; otherwise the run ends `not_evaluated` with that reason. Amended by D-58: only differing IfcMapConversions are a `fail`; IfcSite-only differences are a `warning`. | Unit conversion is done by the geometry kernel; differing georeferencing would make every result meaningless. |
| L7 | Tolerance: a pair is a hard clash when penetration depth **> 0.010 m**. Touching or penetration ≤ 10 mm is not a clash. Tolerance is a run parameter (default 0.010, allowed 0–0.5 m). | Common coordination default; recorded so FP/FN numbers have a fixed meaning. |
| L8 | Engines benchmarked: (A) `ifcopenshell.geom.tree.clash_intersection_many` (LGPL-3.0, already a dependency); (B) axis-aligned bounding-box overlap baseline (own code, numpy). No new dependency. | License-compatible, measurable; (B) shows what a naive engine gets wrong. |
| L9 | (Added during T4, lead) A clash run compares elements of **different** models only; a project with fewer than two models with a revision ends `not_evaluated`. | Coordination clashes are between disciplines; in-model overlaps belong to the model's own audit. |
| L10 | (Added during T6, lead) The viewer shows one model at a time, so a clash row links each element into its own model's viewer, focused on it, instead of one view focusing both. | A federated viewer is out of this slice. |

## 1. R5 data model (task T1)

Migration `0017_auth.py` (down-revision `0016`). Tables in `src/axiom/repo/tables.py`:

```
users          id PK, name TEXT UNIQUE NOT NULL (1–80 chars), created_at, disabled_at NULL
api_tokens     id PK, user_id FK users, token_sha256 CHAR(64) UNIQUE NOT NULL, label TEXT,
               created_at, last_used_at NULL, revoked_at NULL
project_members project_id FK projects, user_id FK users, role TEXT CHECK in (viewer,editor,owner),
               created_at;  PK (project_id, user_id)
audit_log      id PK, at, user_id NULL FK users, method TEXT, path TEXT, project_id NULL,
               status INT, action TEXT NULL, detail TEXT NULL   -- append-only, never updated/deleted
```

Pure kernel `src/axiom/auth.py` (no DB):

```python
Role = Literal["viewer", "editor", "owner"]
Action = Literal["read", "write", "approve", "admin"]
REQUIRED: dict[Action, Role] = {"read": "viewer", "write": "editor", "approve": "owner", "admin": "owner"}
def allows(role: Role | None, action: Action) -> bool
def new_token() -> str                       # "axm_" + secrets.token_urlsafe(32)
def hash_token(token: str) -> str            # sha256 hex
```

Repo `src/axiom/repo/auth.py` and service `src/axiom/services/auth.py`:

```python
create_user(engine, name) -> int                      # ValueError on duplicate/invalid name
issue_token(engine, user_id, label=None) -> str       # returns the plaintext once
revoke_token(engine, token_id) -> None
user_for_token(engine, token) -> User | None          # None when unknown, revoked, or user disabled;
                                                      # updates last_used_at
set_member(engine, project_id, user_id, role) -> None # upsert
remove_member(engine, project_id, user_id) -> None
role_in(engine, user_id, project_id) -> Role | None
member_project_ids(engine, user_id) -> list[int]
record(engine, *, user_id, method, path, project_id, status, action=None, detail=None) -> None
list_audit_log(engine, project_id=None, limit=100) -> list[dict]
```

`User` is a frozen dataclass `(id, name)`. CLI (Typer sub-app `axiom user`): `add NAME`,
`token NAME [--label L]` (prints the token once), `revoke TOKEN_ID`, `member PROJECT NAME ROLE`,
`log [--project P]`. CLI is the only way to create users in this slice.

## 2. R5 enforcement (task T3)

- `config.py`: `auth: bool` from `AXIOM_AUTH` (`on|1|true`), `project_quota_mb: int` from
  `AXIOM_PROJECT_QUOTA_MB` (default 0 = unlimited; T5 uses it). L4 start-up check raises `ValueError` in
  `create_app`.
- `src/axiom/api/auth.py`: dependency `current_user(request) -> User | None` (auth off → `None` = local
  owner; auth on → bearer token or 401 `unauthenticated`). `require(action)` dependency factories that
  resolve the route's resource to a project through `src/axiom/repo/scope.py`:
  `project_of(engine, kind, id) -> int` for kinds `project, model, revision, audit, comparison, edit, job,
  ids_entry` (LookupError → 404). Non-member → 404, low role → 403 `forbidden`.
- **Every** route in `routes.py` and `edits.py` declares its action. Mapping:
  - read: every GET on a project resource, `POST /projects/{id}/query`, `POST /copilot/query`
    (copilot tools stay read-only for viewers: `propose_edit` returns a ToolError unless role ≥ editor).
  - write: upload revision, create model, issues PUT, IDS add/patch/delete/default, `POST /comparisons`,
    propose edit, reject edit.
  - approve: approve/apply/undo edit, gate-policy PUT, certificates POST, revision stage PUT.
  - authenticated, no project: `GET /projects` (only member projects), `POST /projects` (caller becomes
    owner), `POST /ids`, `GET /vocab/packs`, `GET /copilot`, `GET /jobs/{id}` (resolved via its model).
  - public: none under `/api/v1` (see amendment).
- Edit actions record the acting user's name in `proposed_by` / `approved_by` (auth off: `"local"`).
- Middleware writes one `audit_log` row for every non-GET request and every 401/403 (any method).
- Error codes: 401 `unauthenticated` with `WWW-Authenticate: Bearer`, 403 `forbidden`.
- Tests prove, for **every** route in the OpenAPI schema, that a non-member gets 404 (or 401 without a
  token) — enumerate `app.routes`, so a new route without a declared action fails the suite.
- After API changes: `uv run python scripts/export_openapi.py && (cd apps/web && npm run gen:api)`.

## 3. R5 operations (task T5)

- `src/axiom/backup.py` + CLI `axiom backup OUT.tar.gz` / `axiom restore IN.tar.gz --data-dir D`:
  SQLite online backup API (consistent while the server runs) + `files/` content-addressed blobs +
  `manifest.json` (version, alembic head, sha256 of every file). Restore refuses a non-empty data dir,
  verifies every hash before writing, then runs migrations. Postgres URL → clear error (not supported).
- Quota: upload rejected with 413 `quota_exceeded` when the project's stored revision bytes plus the
  upload exceed `project_quota_mb` (> 0). Counted from stored revisions' file sizes.
- Drills (tests): (a) backup → wipe → restore → same projects, revisions, findings, file hashes;
  (b) worker crash: a job kind whose child calls `os._exit(1)` and one that exceeds the memory limit both
  end in `error` with the generic message, and the next queued job still succeeds; (c) a job left
  `running` by a killed API process is marked `error` on restart (`Runner.recover`).

## 4. R4 clash kernel and benchmark (task T2)

`src/axiom/clash/` (no DB, no API):

```python
@dataclass(frozen=True)
class Clash:
    a: str; b: str                    # GlobalIds; (a, b) sorted so a pair is reported once
    depth_m: float                    # penetration depth, metres
    point: tuple[float, float, float] # representative contact point, world metres

Engine = Callable[[ifcopenshell.file, ifcopenshell.file, float], list[Clash]]
def clash_tree(a: ifcopenshell.file, b: ifcopenshell.file, tolerance_m: float) -> list[Clash]  # engine A
def clash_aabb(a: ifcopenshell.file, b: ifcopenshell.file, tolerance_m: float) -> list[Clash]  # engine B
ENGINES: dict[str, Engine] = {"ifcopenshell-tree": clash_tree, "aabb": clash_aabb}
```

Both engines clash every `IfcElement` with body geometry in `a` against every one in `b`; when `a is b`
they clash within one model (no self-pairs, no duplicate pairs). Openings, spaces and annotations are
excluded. Engine A tessellates with `use-world-coords` into `ifcopenshell.geom.tree` and calls
`clash_intersection_many(..., tolerance=tolerance_m, check_all=True)`, keeping depth > tolerance.
Engine B tessellates the same way and reports bounding boxes overlapping by more than the tolerance on
all three axes (depth = smallest axis overlap, point = overlap box centre).

Fixture corpus `tests/fixtures/clash_factory.py`: two IFC4 models (structure: slabs/columns/beams;
MEP: duct/pipe segments as extruded profiles) built with `ifcopenshell.api`, metres, plus one copy of the
MEP model authored in **millimetres** (same geometry). Every element pair of interest carries a label in
`tests/fixtures/expected/clash.yaml`:

| case | geometry | expected |
|---|---|---|
| deep | pipe through beam, 50 mm overlap | clash |
| shallow | 5 mm overlap | not clash (≤ tolerance) |
| touching | faces coincide | not clash |
| gap | 1 mm apart | not clash |
| contained | small box fully inside a column | clash |
| lshape | L-shaped duct whose AABB overlaps a column but solid does not | not clash |
| diagonal | diagonal pipe crossing a beam corner region, AABB overlap, no solid overlap | not clash |
| crossmodel_mm | deep case, MEP model in millimetres | clash (same depth ±1 mm) |

Tests: engine A has **0 FP and 0 FN** on the corpus; engine B is reported, not asserted to be perfect
(it is expected to flag `lshape` and `diagonal`). `benchmarks/clash.py` prints and writes
`benchmarks/RESULTS-clash.md`: per engine TP/FP/FN/TN, precision, recall, wall time, element count, plus
a scaling run on a generated grid (≥ 1 000 elements).

## 5. R4 clash service, API and BCF (task T4, after T2 and T3 are merged)

- Migration `0018_clash.py`: `clash_runs (id, project_id, created_at, tolerance_m, status
  ('done','not_evaluated','error'), reason NULL, revision_ids JSON, engine TEXT, duration_s)` and
  `clash_results (id, run_id, a_revision_id, a_global_id, a_ifc_class, b_revision_id, b_global_id,
  b_ifc_class, depth_m, x, y, z)`.
- `src/axiom/services/clash.py`: `run(engine, project_id, files_dir, tolerance_m=0.010)` takes the
  latest revision of every model, applies L6 (coordination `georeferencing` fail → `not_evaluated`),
  runs engine A, stores results. Runs as job kind `clash` (`services/jobs.py`, `jobs/kinds.py`).
- Routes (all authorized, §2): `POST /projects/{id}/clash-runs` (write, 202 + job),
  `GET /projects/{id}/clash-runs` (read), `GET /clash-runs/{run_id}` (read; scope kind `clash_run`),
  `GET /clash-runs/{run_id}/results?offset&limit` (read), `GET /clash-runs/{run_id}/bcf` (read).
- BCF 3.0 export (reuse the D-25 builder style): one topic per clash, GUID = uuid5(namespace,
  `"clash:" + a_global_id + ":" + b_global_id`), title `"<a_class> × <b_class>"`, description with depth in
  mm and model names; viewpoint selects both GlobalIds, camera looks at the clash point from a fixed
  offset. A test re-reads the file with `bcf-client` and validates topic count, GUIDs and selections.

## 6. Web (task T6, after T3; clash panel after T4)

- Token field (Settings/sign-in screen) stored in `sessionStorage`; API client sends
  `Authorization: Bearer`; a 401 shows the sign-in screen; a 403 shows a plain "your role does not allow
  this" message. Auth-off servers keep working with no token.
- Coordination page: "Run clash check" (tolerance input in mm, default 10), run list, results table
  (class × class, depth mm, elements), "Download BCF", click a row → viewer focuses both elements.
- en/ru/kk strings for every new label.

## 7. Workload measurement and storage decision (Claude)

`benchmarks/workload.py`: N concurrent readers + 1 writer + queued audits against SQLite on the
reference fixtures; record p50/p95 latency, `database is locked` errors, job throughput. Decision D-57
records SQLite vs shared database and local vs distributed jobs from those numbers.

## 8. Ownership and order

| Task | Owner | Branch / worktree | May touch | Depends on |
|---|---|---|---|---|
| T1 auth-core | Codex | `agent/p18-codex-auth-core`, `../axiom-bim-p18-auth-core` | `src/axiom/auth.py`, `src/axiom/repo/auth.py`, `src/axiom/services/auth.py`, `src/axiom/repo/tables.py`, `src/axiom/repo/migrations/versions/0017_auth.py`, `src/axiom/cli.py`, `tests/test_auth.py`, `tests/test_migrations.py` | — |
| T2 clash-kernel | Codex | `agent/p18-codex-clash-kernel`, `../axiom-bim-p18-clash-kernel` | `src/axiom/clash/**`, `tests/fixtures/clash_factory.py`, `tests/fixtures/expected/clash.yaml`, `tests/test_clash.py`, `benchmarks/clash.py`, `benchmarks/RESULTS-clash.md` | — |
| T3 auth-api | Codex | `agent/p18-codex-auth-api` | `src/axiom/config.py`, `src/axiom/api/**`, `src/axiom/repo/scope.py`, `src/axiom/copilot/tools.py`, `src/axiom/services/edits.py`, `tests/test_api_auth.py`, `tests/conftest.py`, existing API tests only where auth fixtures require, `openapi.json`, `apps/web/src/api/schema.d.ts` | T1 |
| T4 clash-service | Codex | `agent/p18-codex-clash-service` | `src/axiom/services/clash.py`, `src/axiom/repo/clash.py`, `src/axiom/repo/tables.py`, migration `0018_clash.py`, `src/axiom/services/jobs.py`, `src/axiom/jobs/kinds.py`, `src/axiom/api/routes.py`, `src/axiom/api/schemas.py`, `src/axiom/repo/scope.py`, `src/axiom/report/**` (BCF only), `tests/test_clash_service.py`, `openapi.json`, `apps/web/src/api/schema.d.ts` | T2, T3 |
| T5 ops | Codex | `agent/p18-codex-ops` | `src/axiom/backup.py`, `src/axiom/cli.py`, `src/axiom/services/uploads.py`, `src/axiom/repo/revisions.py` (size query only), `tests/test_backup.py`, `tests/test_drills.py`, `tests/jobkinds.py` | T3 |
| T6 web | Codex | `agent/p18-codex-web` | `apps/web/src/**` (not `schema.d.ts`), `apps/web/e2e/auth.spec.ts`, `apps/web/e2e/clash.spec.ts` | T3 (auth part), T4 (clash part) |
| T7 workload + docs | Claude | main | `benchmarks/workload.py`, `docs/**`, `.claude/handoff.md` | T5 |

Parallel waves: {T1, T2} → T3 → {T4, T5} → T6 → T7. Claude reviews each branch, runs
`uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run pytest -q`, web
typecheck/unit/build and Playwright on integrated main, and merges `--no-ff` one branch at a time.

## 9. Acceptance gate (from prompts/P18)

1. Clash false positives/negatives measured per engine on the labelled corpus (`RESULTS-clash.md`);
   engine A 0 FP / 0 FN at the L7 tolerance.
2. BCF clash export re-imports with `bcf-client` (automated). **Real BCF import into an external app
   (BIMcollab Zoom / Solibri / Revit) is an owner gate** — stays pending like P15 until the owner records it.
3. Unauthorized access rejects: every route tested for 401 / 404 / 403 with auth on.
4. Restore drill and worker-failure drills pass (§3).
5. Storage/jobs decision D-57 recorded from measured numbers.

## 10. Gate evidence (2026-11-20, lead)

| Gate | Status | Evidence |
|---|---|---|
| 1 clash FP/FN per engine | met | `benchmarks/RESULTS-clash.md`: ifcopenshell-tree 0 FP / 0 FN on the labelled corpus at 0.010 m; AABB 2 FP (`diagonal`, `lshape`). 1024-element grid in 0.41 s. |
| 2 BCF re-import | automated part met | `tests/test_clash_service.py::test_bcf_reimports_with_one_topic_per_clash` (bcf-client: topic per clash, both GUIDs selected, camera). **External-app import: owner gate, pending.** |
| 3 unauthorized access | met | `tests/test_api_auth.py` enumerates every `/api/v1` route: 401 without token, 404 for outsiders, 403 for too-low roles (clash routes included). Web: `e2e/auth.spec.ts`. |
| 4 restore + worker drills | met | `tests/test_backup.py` (backup → wipe → restore, tamper rejection, older-DB migration), `tests/test_drills.py` (failed child, orphan recovery); quota `tests/test_quota.py`. |
| 5 D-57 | met | `docs/DECISIONS.md` D-57 from `benchmarks/RESULTS-workload.md`. |

Integrated main: ruff clean, pytest 605 passed / 1 skipped / 1 xfailed, web typecheck + 30 unit tests + build, Playwright 11/11 (incl. `clash.spec.ts`, `auth.spec.ts`).

## Open (owner)

- Override any of L1–L8.
- Real external-app BCF import of a clash export (gate 2).
- Native-speaker review of new ru/kk strings.
