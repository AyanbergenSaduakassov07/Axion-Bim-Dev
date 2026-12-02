# P20 contract — real-model hardening, first wave (C1 + C2)

Frozen 2026-11-21 at private main `b5ce6be`. Source: [assessment](../../assessment/2026-11-21-real-models.md) §2 P0,
data [RESULTS-enterprise](../../../benchmarks/RESULTS-enterprise.md), phase prompt
P20 (prompt retired; see [INDEX](../../../prompts/INDEX.md)). C3–C6 get their own contract rows after this wave merges.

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

## C1b — clash triage web (Claude, `agent/p20-claude-c1-clash-web`, worktree `../axiom-bim-dev-p20-c1b`)

Owned paths: `apps/web/src/pages/Clash.tsx` (may split into `apps/web/src/pages/clash/*`), `apps/web/src/api/queries.ts`
(clash hooks only), `apps/web/src/i18n-ru.ts`, `apps/web/src/i18n-kk.ts`, `apps/web/src/pages/Quality.tsx` (MHI badge
wording only, follow-up F2), Playwright specs for the clash page.

Frozen API slice (merged in C1a; C1b changes no backend code):
- `POST /projects/{id}/clash-runs` with `model_pairs` (null = all pairs) and `ignore_rules` (null = L4 defaults, `[]` = none).
- `GET /projects/{id}/clash-runs`, `GET /clash-runs/{id}` → `ClashRunOut` (`model_pairs`, `ignore_rules`,
  `ignored_count`, `skipped_count`, `skipped[]`).
- `GET /clash-runs/{id}/groups?by=element|storey|class_pair&offset&limit` → `ClashGroupPage`.
- `GET /clash-runs/{id}/results?offset&limit&status&group_by&group` → `ClashResultPage` (items carry `status`).
- `GET /clash-runs/{id}/compare[?against=]` → `ClashComparison`.
- `PUT /projects/{id}/clash-status` `{clash_key, status: "approved" | null}` → 204.

UI: pair picker (all pairs default), ignore-rule list showing the L4 defaults (add/remove, "none"), group-by switch with
drill-down into a group's results, status badge per result + approve/clear, comparison counts new/active/resolved,
skipped-shape count with ids. en/ru/kk strings. Playwright on the fixture project: run with one pair, group switch,
drill-down, approve persists after reload.

## F1 — small backend follow-ups (Codex, `agent/p20-codex-f1-followups`, worktree `../axiom-bim-dev-p20-f1`)

Owned paths: `src/axiom/conformance.py`, `src/axiom/services/clash.py` (`run` only), `tests/test_conformance*.py`,
`tests/test_clash*.py` (new tests only; existing known-answer tests untouched).
1. Conformance `_assertion` names some violations whose message starts with a base64 GlobalId line `schema:On instance:`
   instead of the violated rule/attribute. Name them by the rule/attribute as for the other messages. This changes
   those identity keys once; the commit message says so.
2. `services/clash.run` calls `_resolve_pairs` outside the job's try, so a model that loses its revision while the job
   is queued fails without a stored run. Store a `not_evaluated` run with a reason instead; the API's synchronous 422
   validation is unchanged.
Acceptance: a failing test first for each; `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` green.

## C2 — gate calibration (Claude, `agent/p20-claude-c2-gate`, worktree `../axiom-bim-dev-p20-c2`)

Owned paths: `src/axiom/score/gate.py`, `src/axiom/services/gate.py`, `tests/test_gate*.py`,
`tests/test_completeness_gate.py`, `apps/web/src/pages/Gate.tsx`, gate reason strings in i18n en/ru/kk,
`docs/archive/p20/c2-corpus.md`.

- `decide(...)` takes `report_only: set[str]` (identity keys, default empty). Those findings never count as
  `blocking_findings`; they still count in `open_findings` and make the decision at best `accepted_with_comments`.
  New reason `{"code": "schema_report_only", "n": k}` when k > 0.
- `services/gate.py` computes `report_only` from the findings and the revision stage (L2) and returns
  `schema_blocks: bool` next to `policy`.
- Gate page shows the new reason and, when stage is unset, a hint that concept/design relax schema where-rules.
- Corpus rerun on `demo/real/`: table of every revision, decision before → after and the reason codes that
  changed, in `docs/archive/p20/c2-corpus.md`.
- MHI floor evidence (lead amendment 2026-11-21): `c2-corpus.md` states, per concept/design revision, whether
  `score_below_minimum` alone still rejects after L2. The displayed MHI and `min_score` stay unchanged. If the
  floor still rejects early-stage vendor exports, record it as an open lead question (options: stage-specific
  `min_score` defaults via the existing stage policy, or accept the rejection) for the owner; do not change it.
- Tests: concept/design + where-rule fail → not blocking; working/as_built/unset → blocking; UR1 and schema-layer
  fail always block; validator error/not_evaluated still never `accepted`.

## C3 — beam inputs from IFC (Codex, `agent/p20-codex-c3-beam-inputs`, worktree `../axiom-bim-dev-p20-c3`)

Owned paths: new `src/axiom/beam_inputs.py`, `src/axiom/services/analysis.py`, `src/axiom/api/analysis.py` (response
fields only), `apps/web/src/pages/Analysis.tsx` + its ru/kk strings, `tests/test_beam_inputs.py`,
`tests/test_api_analysis.py`, `tests/test_beam_analysis.py` (new tests only), generated API files. Migration `0023` only if a new column is unavoidable
(prefer the existing JSON columns).
1. Derive `i_m4` (strong axis), `a_m2`, `e_pa` and self-weight `udl_n_per_m` from the beam's IFC when present:
   `IfcIShapeProfileDef` (OverallWidth, OverallDepth, WebThickness, FlangeThickness; fillets ignored, say so),
   `IfcRectangleProfileDef`, `IfcCircleProfileDef`/`IfcCircleHollowProfileDef`; material from the associated
   `IfcMaterial` / profile set, E from `Pset_MaterialMechanical.YoungModulus`, density from
   `Pset_MaterialCommon.MassDensity`. Lengths through the file's unit scale.
2. Anything the user supplies wins. Each used input carries its source: `user` or `ifc` (+ the IFC entity / pset it
   came from) in the run's stored JSON and the API response. A value that cannot be derived stays missing:
   `insufficient_data` behaviour is unchanged and a missing input never passes.
3. Self-weight is offered as a separate load only when the user confirms it (`idealization_confirmed` rules stay).
4. Non-goals (owner/engineer gate): axis-vs-body offset tolerance, ULS utilisation, load combinations, code references.
Acceptance: known-answer tests for each profile type (I/rect/circle/hollow, hand-calculated I and A, ≤0.1 %); a
generated IFC beam with profile + material runs with no user I/E; user override wins; missing material keeps
`e_pa` missing; ruff + pytest green; openapi + schema.d.ts regenerated; web typecheck/unit/build green (lead runs
Playwright).

Lead review (2026-11-22): owner approved the section and material formulas; provenance stays response-only, so the
offered self-weight is shown as `ifc` and the applied load is stored as a user load without a request flag. Lead fix
after review: a material property with no property unit and no matching project unit is no longer assumed SI; an
ambiguous magnitude stays missing.

## C5 — georeference offsets (Codex, `agent/p20-codex-c5-georef`, worktree `../axiom-bim-dev-p20-c5`)

Owned paths: `src/axiom/extract/extractor.py` (`_georef` only), `src/axiom/coordination.py`,
`apps/web/src/pages/Coordination.tsx` + its ru/kk strings, `tests/test_coordination*.py`, `tests/test_extract*.py`
(new tests only), generated API files.
1. `_georef` also records the map rotation in degrees (from `XAxisAbscissa`/`XAxisOrdinate`, null when absent) and
   the IfcSite reference elevation when present. Existing keys keep their meaning.
2. The georeferencing check's `actual` gains `offsets`: for each model against the first model (by name order) that
   has the same kind of georeference — `dE_m`, `dN_m`, `dH_m`, `horizontal_m`, `rotation_deg` for map conversions;
   great-circle `horizontal_m` for IfcSite lat/long; null when not comparable (different kinds or a missing
   georef). Pass/warning/fail rules unchanged.
3. Coordination page shows the offsets next to each model, in m (cm below 1 m) and degrees, so the Revit
   ARC/STR offset of 25.85 km and a 2 cm offset read differently. The earlier Revit baseline came from the
   fractional-arcsecond parsing bug fixed in C5.
Acceptance: unit tests with known offsets (incl. rotation and a lat/long pair with a hand-computed distance);
existing coordination tests untouched; ruff + pytest green; openapi + schema.d.ts regenerated if the shape is
typed; web typecheck/unit/build green.

## C4 — viewer (Codex, `agent/p20-codex-c4-viewer`, worktree `../axiom-bim-dev-p20-c4`)

Goal: let a coordinator inspect the latest project revisions together in an on-demand 3D view opened from
the Clash panel on the project Overview. A clash result opens the two revisions recorded on that result
and highlights both elements. The viewer provides one adjustable axis-aligned section box with a reset
and fits the full extent of long models. Preserve existing single-revision viewer behavior and Mac
trackpad navigation.

Owned paths: `apps/web/src/viewer/*`, `apps/web/src/pages/Clash.tsx`,
`apps/web/src/pages/clash/*` (3D entry and panel only), viewer strings in `apps/web/src/i18n-ru.ts` and
`apps/web/src/i18n-kk.ts`, and new `apps/web/e2e/viewer.spec.ts`.

Frozen API slice (existing read endpoints):

- `GET /projects/{project_id}/coordination` provides model names, latest revision IDs and the georeferencing
  verdict. Models without a revision are omitted from the scene.
- `GET /clash-runs/{run_id}/results` provides each side's revision ID and GlobalId. Resolve element identity
  by the pair of values so the same GlobalId in two revisions stays distinct.
- `GET /revisions/{revision_id}` provides `file_sha256`. Load geometry through
  `GET /revisions/{revision_id}/file` with the existing authenticated viewer fetch path.

Acceptance (Playwright tests in `viewer.spec.ts`):

- `federates project revisions in one scene` — show all six Schependomlaan revisions in one scene and
  inspect a known aligned feature across two disciplines to check that relative IFC placements are preserved.
- `focuses both elements on the clash result revisions` — a synthetic clash fixture with a newer delivery
  and a GlobalId shared by the two result revisions still highlights the two recorded elements and fits them
  together. If an element has no renderable geometry, show which side is missing.
- `clips and resets the section box` — adjust a box face on a known fixture, verify geometry beyond it is
  clipped, and reset to restore that geometry.
- `fits both ends of Chesapeake` — after focusing a local area, Fit puts both ends of the bridge-tunnel
  within the viewport and camera clipping planes.
- `preserves single-model navigation` — existing Explorer focus, keyboard controls and Fit still work.

Keep the trackpad unit tests passing and confirm pinch toward the cursor, two-finger pan and mouse-wheel
dolly on a Mac. Web typecheck, unit tests and build pass. Keep corpus IFCs out of Git.

Non-goals: measure tool, editing or saving section boxes, cross-CRS reprojection or manual alignment, clash
recomputation, backend or API changes.

Lead decisions (2026-11-22):

1. The Clash panel on the project Overview is the only entry point for this slice, and opening a clash
   result uses the two revision IDs recorded on that result.
2. Mirror D-58. The latest-revision scene is blocked when the coordination georeferencing verdict is
   `fail` (incompatible IfcMapConversions) and shows the coordination `warning` (differing or missing
   IfcSite reference) without blocking. The viewer does not apply C5's reported offsets as transforms.
3. Corpus specs are opt-in: they read `AXIOM_CORPUS_DIR` and `test.skip` when it is unset. When it is
   set it names a directory holding the Schependomlaan and Chesapeake IFCs, copied or linked from
   `demo/real/models` outside Git. Corpus specs keep the default 60 s per-test timeout and add no
   separate load-time or memory budget; synthetic-fixture specs always run.

## Integration

Order: C2 (small, owner-approved) → C1a → C1b. Wave 2: F1 and C1b in parallel (disjoint paths), F1 merges first. Wave 3: C3 and C5 in parallel (disjoint), merged after wave 2; C4 viewer after C5. Each: worker report → other agent reviews read-only (Codex reviews
C2, Claude reviews C1a) → lead merges, reruns full backend + web checks, updates this file's status → push
private `origin` only.

## Status

| Task | Owner | Branch | State |
|---|---|---|---|
| C1a | Codex | agent/p20-codex-c1-clash-triage | merged e5ddf7d; lead gate Schependomlaan 188 element groups (3,058 clashes, 6 subcontractor pairs) |
| C1b | Claude | agent/p20-claude-c1-clash-web | merged ca73e3e; Codex review (8 findings) fixed in cef7679; Playwright 20/20 |
| F1 | Codex | agent/p20-codex-f1-followups | merged adb7ff8 (Claude reviewed); pytest 765 passed |
| C3 | Codex | agent/p20-codex-c3-beam-inputs | merged c8c2455; lead fix 3bfac25 (undeclared material units stay missing); pytest 796, web unit 33, Playwright 20/20 |
| C5 | Codex | agent/p20-codex-c5-georef | merged; lead fix: offsets own field; Revit ARC/STR baseline is 25.85 km after the fractional-arcsecond parsing fix |
| C4 | Codex | agent/p20-codex-c4-viewer | merged 3262240 (Claude/Opus reviewed: approve; lead fixes: spec waits for camera settle and geometry load, section planes clip models only, unique clash 3D button names); web unit 36, Playwright 25/25 incl. corpus specs; Mac trackpad hand check pending |
| C2 | Claude | agent/p20-claude-c2-gate | merged 2c51395; owner Q1-Q3 in c2-corpus.md |
| C6 | Claude | main (no code) | 2026-11-25 run on d3169be: 747/753 ok, same as 2026-11-21; the 6 fails are copilot 403 with egress off (intended). Clash now computes real results (Schependomlaan 10,064 all-pairs in 125 s, Clinic 3,285, European 5,929, buildingSMART 1, Revit 0 since ARC/STR are 25.85 km apart) where the baseline returned not_evaluated. New baseline demo/real/real_demo.json (gitignored) |

## Deferred (paused 2026-11-21)

1. C1b clash web (Claude): freeze its API slice here first, then build.
2. Owner questions Q1–Q3 in [c2-corpus.md](c2-corpus.md).
3. Follow-ups (small, Codex-able):
   - conformance `_assertion` names base64 GlobalId violations `schema:On instance:` — done 14f4083 (F1);
   - Quality page MHI badge wording counts report-only criticals — done 96c748a (badge adds the gate's report-only
     note; count excludes report-only criticals since the badge-count merge, gate returns `report_only_keys`);
   - clash `groups()` loads every row per call — done 96c748a (SQL GROUP BY, paginated in SQL);
   - `services/clash.run` resolves pairs outside the job try — done 96c748a (failure stored as `error` run).
4. C4 follow-ups (2026-11-25 review):
   - section box readouts show recentred scene coordinates, not IFC coordinates (`SectionControls.tsx`); relabelled "Recentred scene coordinates" in 4b1ddfb;
   - the clash 3D dialog opens without showing the coordination georef verdict; decision 2 covers only the
     latest-revision scene. Done 2026-11-27 (owner delegated): the clash dialog shows `fail`/`warning` as a non-blocking note.
4. Next contract rows: C3 beam inputs from IFC, C5 georef offsets (Codex); C4 viewer after.
