# P20 contract — real-model hardening, first wave (C1 + C2)

Frozen 2026-11-21 at private main `b5ce6be`. Source: [assessment](../assessment/2026-11-21-real-models.md) §2 P0,
data [RESULTS-enterprise](../../benchmarks/RESULTS-enterprise.md), phase prompt
[P20](../../prompts/P20-real-model-hardening.md). C3–C6 get their own contract rows after this wave merges.

## Outcome

A coordinator gets a clash work list they can triage (pairs, ignore rules, groups, status, run-to-run change), and
a vendor export at concept/design stage is no longer rejected only for exporter where-rule findings.

## Non-goals

- No new clash engine, no new geometry dependency, no viewer work (C4).
- No per-project configurable schema policy (stage-derived only, see L2). No change to the MHI score: where-rule
  findings still lower `model_consistency`, so a low score can still reject.
- No IFC files in git. Real-corpus numbers come from `demo/real/` (gitignored), run by the lead.

## Lead decisions

- **L1** Clash identity across runs = `clash_key`: `"{model_id_lo}:{gid_lo}|{model_id_hi}:{gid_hi}"`, sides sorted by
  (model_id, global_id). Model id, not revision id, so a clash keeps its key when a new revision lands.
- **L2** (owner decision 2026-11-21) Schema where-rule findings are report-only at stages `concept` and `design`;
  they block at `working` and `as_built`, and when the revision stage is not set (conservative: set the stage to
  relax it). "Where-rule finding" = rule_id `IFC-SCHEMA`, `evidence.layer == "express_rules"`, and the violated rule
  is not `IfcRoot.UR1` (duplicate GlobalIds always block). Schema-layer findings (types, cardinality) and
  validator `error` / `not_evaluated` / `insufficient_data` are unchanged: a missing-input check never passes.
- **L3** Clash status: derived `new` (key absent from the compared run) or `active` (present); `resolved` exists only
  in a comparison (in the compared run, absent now). The user may set `approved` (taken as is) per project and
  `clash_key`; it persists across runs until cleared. No other user states.
- **L4** Default ignore rules (applied when the request omits `ignore_rules`; `[]` disables them):
  `IfcCovering` vs any class, `IfcFurnishingElement` vs any class. Stored on the run so a reader sees what was hidden.
- **L5** Migrations: C1 owns `0022`. C2 needs none.
- **L6** Generated `apps/web/src/api/openapi.json` / `schema.d.ts`: each branch regenerates its own; the lead
  regenerates once more at each merge.

## C1a — clash triage backend (Codex, `agent/p20-codex-c1-clash-triage`, worktree `../axiom-bim-dev-p20-c1`)

Owned paths: `src/axiom/clash/__init__.py`, `src/axiom/services/clash.py`, `src/axiom/repo/clash.py`,
`src/axiom/api/clash.py`, clash tables in `src/axiom/repo/tables.py`, `src/axiom/repo/migrations/versions/0022_clash_triage.py`,
`src/axiom/jobs/kinds.py` (clash payload only), `src/axiom/report/bcf.py` (only if a new field must pass through),
`tests/test_clash*.py`, `tests/fixtures/clash_factory.py`, generated API files.

Interface (all additive; existing requests and responses stay valid):

1. `POST /projects/{id}/clash-runs` body gains
   - `model_pairs: list[[int, int]] | null` — model ids; null = every cross-model pair (today's behaviour). 422 when
     a pair names a model outside the project, the same model twice, or a model with no revision.
   - `ignore_rules: list[{a_class: str, b_class: str}] | null` — `"*"` matches any class; a rule matches either
     orientation; class match is exact `is_a()` name. null = L4 defaults.
2. `clash_runs` gains `model_pairs` (JSON, resolved pairs actually run), `ignore_rules` (JSON, effective rules),
   `ignored_count` (int), `skipped_count` (int), `skipped` (JSON list, max 200: `{revision_id, global_id,
   ifc_class, reason}` with reason ≤ 200 chars). `_meshes` reports skipped elements to its caller instead of only
   logging; the existing log line stays.
3. `clash_results` gains `clash_key` (L1, indexed with run_id), `a_storey`, `b_storey` (name of the containing
   IfcBuildingStorey via `ifcopenshell.util.element.get_container`, walking up; null when none).
4. `GET /clash-runs/{id}/results` items gain `clash_key`, `a_storey`, `b_storey`, `status` (`new|active|approved`,
   L3, compared against the previous `done` run of the same project and mode). Optional query filters
   `status`, `group_by` + `group` (see 5) — keep it to what the web page needs to drill into a group.
5. `GET /clash-runs/{id}/groups?by=element|storey|class_pair` → `{by, total_groups, items: [{key, label, count,
   max_depth_m, statuses: {new, active, approved}}]}`, sorted by count desc, paged like results.
   - `element`: key = the GlobalId that appears in the most results of the run on either side (ties: lower
     GlobalId); each result belongs to exactly one group.
   - `storey`: `a_storey` (fallback `b_storey`, then `"(no storey)"`).
   - `class_pair`: sorted `"{class}|{class}"`.
6. `GET /clash-runs/{id}/compare?against={run_id}` (default: previous `done` run, same project and mode) →
   `{run_id, against_run_id | null, new, active, resolved, resolved_items: [{clash_key, a_global_id, b_global_id,
   a_ifc_class, b_ifc_class}]}` (resolved_items capped at 500). 422 when `against` belongs to another project.
7. `PUT /projects/{id}/clash-status` body `{clash_key, status: "approved" | null}` (null clears). Write permission.
   New table `clash_statuses(project_id, clash_key, status, updated_at, updated_by nullable)` unique
   `(project_id, clash_key)`.
8. Auth: new routes reuse `require(...)` exactly as the existing clash routes do; auth-off 404 behaviour unchanged.

Acceptance (Codex runs, lead re-runs):
- Known-answer fixtures unchanged: `tests/test_clash.py`, `tests/fixtures/clash_labels.yaml` pass untouched.
- New tests, failing first: pair selection (one pair of three models runs only that pair); ignore rule both
  orientations and `*`; `[]` disables defaults; skipped shape stored (curve-only Body fixture); clash_key stable
  across two revisions of the same model; status new→active across two runs; approved persists into a third run;
  compare counts new/active/resolved; groups by each mode with counts summing to `total`; 422 cases; auth on/off.
- Migration upgrade/downgrade test like the existing ones.
- `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` green; openapi + schema.d.ts regenerated.
- Lead gate (real corpus): Schependomlaan with design-vs-subcontractor pairs excluded and L4 defaults →
  `groups?by=element` total < 2,000.

## C1b — clash triage web (Claude, after C1a merges, `agent/p20-claude-c1-clash-web`)

`apps/web/src/pages/Clash.tsx`, `apps/web/src/api/queries.ts`, i18n en/ru/kk: pair picker, ignore-rule list (defaults
shown), group-by switch with drill-down, status badge + approve, comparison counts, skipped-shape count with ids.
Playwright on the fixture project. Frozen separately once C1a's API is merged.

## C2 — gate calibration (Claude, `agent/p20-claude-c2-gate`, worktree `../axiom-bim-dev-p20-c2`)

Owned paths: `src/axiom/score/gate.py`, `src/axiom/services/gate.py`, `tests/test_gate*.py`,
`tests/test_completeness_gate.py`, `apps/web/src/pages/Gate.tsx`, gate reason strings in i18n en/ru/kk,
`docs/p20/c2-corpus.md`.

- `decide(...)` takes `report_only: set[str]` (identity keys, default empty). Those findings never count as
  `blocking_findings`; they still count in `open_findings` and make the decision at best `accepted_with_comments`.
  New reason `{"code": "schema_report_only", "n": k}` when k > 0.
- `services/gate.py` computes `report_only` from the findings and the revision stage (L2) and returns
  `schema_blocks: bool` next to `policy`.
- Gate page shows the new reason and, when stage is unset, a hint that concept/design relax schema where-rules.
- Corpus rerun on `demo/real/`: table of every revision, decision before → after and the reason codes that
  changed, in `docs/p20/c2-corpus.md`.
- MHI floor evidence (lead amendment 2026-11-21): `c2-corpus.md` states, per concept/design revision, whether
  `score_below_minimum` alone still rejects after L2. The displayed MHI and `min_score` stay unchanged. If the
  floor still rejects early-stage vendor exports, record it as an open lead question (options: stage-specific
  `min_score` defaults via the existing stage policy, or accept the rejection) for the owner; do not change it.
- Tests: concept/design + where-rule fail → not blocking; working/as_built/unset → blocking; UR1 and schema-layer
  fail always block; validator error/not_evaluated still never `accepted`.

## Integration

Order: C2 (small, owner-approved) → C1a → C1b. Each: worker report → other agent reviews read-only (Codex reviews
C2, Claude reviews C1a) → lead merges, reruns full backend + web checks, updates this file's status → push
private `origin` only.

## Status

| Task | Owner | Branch | State |
|---|---|---|---|
| C1a | Codex | agent/p20-codex-c1-clash-triage | merged e5ddf7d; lead gate Schependomlaan 188 element groups (3,058 clashes, 6 subcontractor pairs) |
| C1b | Claude | agent/p20-claude-c1-clash-web | next |
| C2 | Claude | agent/p20-claude-c2-gate | merged 2c51395; owner Q1-Q3 in c2-corpus.md |

## Deferred (paused 2026-11-21)

1. C1b clash web (Claude): freeze its API slice here first, then build.
2. Owner questions Q1–Q3 in [c2-corpus.md](c2-corpus.md).
3. Follow-ups (small, Codex-able):
   - conformance `_assertion` names base64 GlobalId violations `schema:On instance:` (fix changes those keys once);
   - Quality page MHI badge wording counts report-only criticals;
   - clash `groups()` loads every row per call (SQL aggregation if slow);
   - `services/clash.run` resolves pairs outside the job try.
4. Next contract rows: C3 beam inputs from IFC, C5 georef offsets (Codex); C4 viewer after.
