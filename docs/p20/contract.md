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

## C1b — clash triage web (Claude, `agent/p20-claude-c1-clash-web`, base private main `901be23`)

Frozen 2026-11-22 against the merged C1a API (`src/axiom/api/clash.py`) and the current `ClashPanel`
(`apps/web/src/pages/Clash.tsx:81-196`). Web-only: C1a already regenerated `openapi.json` / `schema.d.ts`, so no
backend or `gen:api` run is in scope. If a generated-type field is missing, stop and flag it to the lead rather
than regenerate.

**Owned paths (disjoint from any live worktree):**
`apps/web/src/pages/Clash.tsx`, `apps/web/src/api/queries.ts`, `apps/web/src/api/client.ts` (add the missing type
aliases `ClashGroupPage`, `ClashGroup`, `ClashComparison`, `ClashIdentity`, `ClashStatusIn` next to the existing
`ClashRun`/`ClashResult`/`ClashResultPage` at `client.ts:37-39`), `apps/web/src/i18n-ru.ts`,
`apps/web/src/i18n-kk.ts`, `apps/web/e2e/clash.spec.ts`. English strings are the inline `t("…")` keys (no `en`
file — `i18n.tsx` uses the key as the default), so every new string needs a ru and kk entry.

**Exact existing routes consumed (all merged in C1a):**
- `POST /projects/{id}/clash-runs` — body already has `model_pairs`, `ignore_rules` (plus `tolerance_m`, `mode`,
  `clearance_m`). Extend `useRunClash`'s body type (`queries.ts:265-269`).
- `GET /clash-runs/{id}/results?offset&limit&status&group_by&group` — `useClashResults` (`queries.ts:258-263`)
  sends only `limit` today; add `status`, `group_by`, `group`.
- `GET /clash-runs/{id}/groups?by=element|storey|class_pair&offset&limit` — new `useClashGroups`.
- `GET /clash-runs/{id}/compare?against={run_id}` (default: previous `done` run, same project and mode) — new
  `useClashCompare`.
- `PUT /projects/{id}/clash-status` body `{clash_key, status: "approved" | null}` — new `useSetClashStatus`;
  invalidate `clash-results` and `clash-runs` on success.

**null-vs-empty semantics (must match the backend exactly; empty `model_pairs` is a 422, `5833c45`):**
- `model_pairs`: **omit / null = every cross-model pair** (today's default). The pair picker builds an explicit
  `[[model_id, model_id], …]` list of the pairs the user keeps. Never send `[]` — if the user deselects every
  pair, disable Run. A pair naming a model outside the project, the same model twice, or a model with no revision
  is a 422 (the picker only offers valid project models, so this is a guard, not a flow).
- `ignore_rules`: **omit / null = L4 defaults** (`IfcCovering` vs any, `IfcFurnishingElement` vs any). Show the
  effective rules the run stored (`run.ignore_rules`) as removable chips. **`[]` disables the defaults** — send
  `[]` only when the user explicitly clears all rules. Adding/removing sends the full current list.
- `status` on results: filter chips `new | active | approved`; `compare` reports `new | active | resolved`
  (`resolved` exists only as a run-to-run delta, never as a stored result status).

**Permissions / read-only triage:** follow the established web pattern — **no pre-gating role query.** Read routes
(runs, results, groups, compare) work for every project member. Write actions (Run clash, approve/clear status)
attempt the call and surface a 403 through the shared `ErrorState`, which already renders "Your role in this
project does not allow this." (`ui.tsx:117`). Keep the existing `<ErrorState error={start.error} />` for Run and
add one for the status mutation. Do not add a permissions hook.

**UI / hooks / locale scope (extend `ClashPanel`, do not rewrite it):**
1. Pair picker — multi-select of the project's models → pairs; default state = all pairs (sends null).
2. Ignore-rule list — defaults shown as chips, add a `{a_class, b_class}` rule (`"*"` = any), clear-all sends `[]`.
3. Group-by switch (`element | storey | class_pair`) with drill-down: selecting a group filters `results` via
   `group_by` + `group`; show `total_groups`, per-group `count`, `max_depth_m`, and the `statuses` split.
4. Status badge (`new|active|approved`) per result and an Approve / Clear control calling `PUT clash-status`.
5. Comparison counts — `new / active / resolved` against the previous run, with the `resolved_items` list.
6. Skipped-shape count with ids — `run.skipped_count` and the `run.skipped[]` ids (revision_id, global_id,
   ifc_class, reason), surfaced near the run summary line (`Clash.tsx:177-186`).
- New hooks in `queries.ts`: `useClashGroups`, `useClashCompare`, `useSetClashStatus`; extend `useClashResults`
  and `useRunClash`. Reuse the existing `useJob` run-completion effect (`Clash.tsx:95-101`).

**Fixture browser test:** extend `apps/web/e2e/clash.spec.ts` (the two-model `clash-structure.ifc` /
`clash-mep.ifc` fixture in `apps/web/.e2e`, loaded via `ROOT`). On that project assert: group-by switch renders a
group with a count, a status badge approves and persists on reload, a second run yields compare counts, and the
skipped count shows when a curve-only shape is present. The two-model fixture gives one pair, so pair-exclusion is
only smoke-tested here; multi-model exclusion is the lead's real-corpus check, not the fixture.
Commands (lead reruns): `npm --prefix apps/web run typecheck && npm --prefix apps/web test &&
npm --prefix apps/web run build && npx --prefix apps/web playwright test e2e/clash.spec.ts`; i18n parity check
`npm --prefix apps/web test -- i18n`.

**Real-corpus gate (no new runtime claim here):** after the fixture Playwright is green, the lead drives
`demo/real/` Schependomlaan in the browser, excludes the design-vs-subcontractor pairs with the picker and keeps
L4 defaults, and confirms `groups?by=element` renders the already-measured count (C1a lead gate: 188 element
groups / 3,058 clashes, 6 subcontractor pairs, limit 2,000). C1b claims no new numbers; it renders C1a's.

## C2 — gate calibration (Claude, `agent/p20-claude-c2-gate`, worktree `../axiom-bim-dev-p20-c2`)

Owned paths: `src/axiom/score/gate.py`, `src/axiom/services/gate.py`, `tests/test_gate*.py`,
`tests/test_completeness_gate.py`, `apps/web/src/pages/Gate.tsx`, gate reason strings in i18n en/ru/kk,
`docs/p20/c2-corpus.md`.

> **Merged `2c51395`** (private main). Spec below is the frozen record; three owner questions (Q1–Q3) stay open in
> [c2-corpus.md](c2-corpus.md) and are independent of C1b. No further C2 code until the owner decides.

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

C1 is **not** complete: C1a (backend) is merged, C1b (web) is the next build. C2 is merged; its three owner
questions are open owner decisions, separate from C1b and not a blocker for it.

Private-main evidence (handoff checkpoint 2026-11-21): first wave on `origin/main`, local `901be23` ==
`origin/main`. C2 merged `2c51395`, C1a merged `e5ddf7d`, status commit `79a6e8d` pushed to `origin` only (never
`public`). Checks green on main: pytest 763 passed / 1 skipped / 1 xfailed; ruff clean; web typecheck, unit 33/33,
build; Playwright 19/19. C1a lead real-corpus gate passed (below). No new runtime numbers are claimed in this
planning turn.

| Task | Owner | Branch | State |
|---|---|---|---|
| C1a | Codex | agent/p20-codex-c1-clash-triage | merged `e5ddf7d`; lead gate Schependomlaan 188 element groups (3,058 clashes, 6 subcontractor pairs excluded, limit 2,000) |
| C1b | Claude | agent/p20-claude-c1-clash-web | **next** — scope frozen above |
| C2 | Claude | agent/p20-claude-c2-gate | merged `2c51395`; owner Q1–Q3 open in [c2-corpus.md](c2-corpus.md), separate from C1b |

## Next-up and deferred (updated 2026-11-22)

**Immediate (Claude, lead):** build C1b from the frozen scope above — the only in-flight P20 task. Sequence per
task: C1b → freeze C3 and C5 rows → assign C3/C5 to Codex → C4 viewer → C6 before release. Integrate serially,
rerun full backend + web checks, push `origin` only.

1. **C1b clash web (Claude).** Scope frozen above. Ready to build.
2. **Owner questions Q1–Q3** in [c2-corpus.md](c2-corpus.md) — owner-only, not a C1b blocker. Q1 relax
   schema-layer (inverse/cardinality) findings at concept/design; Q2 MHI floor at concept (lead: keep); Q3 waived
   UR1 (lead: keep waivers uniform). No code until the owner decides.
3. **Prioritized follow-ups** (small; Codex-able unless noted). Ownership / dependency / trigger:
   - **P1 — conformance `_assertion` GlobalId naming** (`src/axiom/conformance.py`): names base64 GlobalId
     violations `schema:On instance:`. Codex. Independent. Changes those findings' identity keys **once**, so
     earlier triage on them goes stale — note it in the commit (like the `For instance:` fix). Do before any wider
     triage history work depends on those keys.
   - **P2 — Quality page MHI badge wording** (`apps/web/src/pages/Quality.tsx:149`): "Blocked by critical findings"
     counts report-only criticals; it describes the MHI, not the gate. Wording only. Claude or Codex. Independent.
   - **P3 — clash `groups()` / `results(group_by=)` SQL aggregation** (`src/axiom/services/clash.py`): loads every
     row of the run per call. **Tie to measured need** — only move to SQL aggregation if C1b browser latency on the
     Schependomlaan corpus shows it; 188 groups / 3,058 rows is small, so this is likely deferred, not done. Codex,
     gated on a measurement from C1b.
   - **P4 — `services/clash.run` pair resolution** (`src/axiom/services/clash.py`): `_resolve_pairs` runs outside
     the job `try`, so a model that loses its revision while queued fails with no stored run. Codex. Independent.
4. **C3 / C5 (Codex, after C1b).** Freeze a contract row for each before branching, one worktree per task.
   - **C3 beam inputs from IFC (P1):** derive I, E, A and self-weight from `IfcProfileDef` / `IfcMaterial` when
     present, source shown; user values still override. Gate (per the phase prompt): known-answer tests on HEA/IPE
     profiles; **owner** — a qualified engineer reviews the tolerance and axis-offset handling before merge.
   - **C5 georeference offsets (P1):** offsets in metres and degrees, base/survey points, on the coordination page.
     Gate: Revit ARC/STR shows the known ~290 km offset.
5. **C4 viewer (P2, after C3/C5).** Federated multi-model view, clash pair in 3D, section box, long-model fit.
   Gate: Playwright on Schependomlaan (6 models) and Chesapeake; trackpad navigation kept (done 2026-11-21).
6. **C6 real-corpus regression.** `scripts/real_models_demo.py` as a manual pre-release check. Gate: 0 failed
   steps apart from the expected copilot 403. Runs before every release.

**Standing evidence gates (owner-driven; unchanged, carried from INDEX.md / P19 plan — not P20 code):**
- External-app **BCF import** pilot (P15/P18, D-54): still pending an outside BIM tool importing Axiom BCF.
- **Revit** open/edit of a generated concept wall (P19 R7): owner acceptance pending.
- Native **ru / kk** review (P18/P19): machine translations in `i18n-ru.ts` / `i18n-kk.ts` await a native reviewer.
- Outside **pilot** user and independent IFCs (R1): still open.
- **R6 engineer benchmark** (P19): a qualified engineer reviews the bounded beam check and tolerances.
- **R8** digital twin: not started — needs a sponsor and data rights (see `docs/p19/plan.md`, grep `R8`).
