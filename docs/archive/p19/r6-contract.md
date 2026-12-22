# P19/R6 contract — bounded analysis, first slice

**Frozen by the lead 2026-11-21.** Owner chose to build unqualified: results carry the warning until a named engineer qualifies the method. Base is private `main` at `e9ce1f4`. Alembic head is `0020`. [P19 plan](plan.md:59) · [Phase gates](../../../prompts/AGENT_ORCHESTRATION.md)

## Outcome

An editor selects one `IfcBeam` from an immutable revision, reviews its IFC-derived axis and span, and enters all engineering assumptions. The run returns end reactions, maximum bending moment and midspan deflection, or `insufficient_data` with the missing fields. The panel, API result and standalone report carry **Not for design — unverified analysis** pending engineer qualification of the specific run. Qualification is recorded externally.

Scope is one horizontal, simply supported, prismatic steel beam with downward uniform transverse loads over its full span. Analysis runs are separate from MHI, audit findings, delivery gates and certificates. Frames, point loads, buckling, strength and code checks, and engineering approval are outside this slice.

## Lead decisions

| # | Proposed decision | Reason |
|---|---|---|
| L17 | Pin each run to `revision_id`, IFC SHA-256 and beam `GlobalId`. Record the resolved STEP ID. Reject an ambiguous GUID before class filtering or calculation. | New model revisions and duplicate identifiers must never change which member a run refers to. |
| L18 | Use one explicit straight IFC `Axis`, with a narrow `Body` fallback when `Axis` is absent. Require the user to confirm that the derived endpoints represent the support centers. | IFC supplies member geometry. The support idealization is an engineering input. |
| L19 | Require `e_pa`, `i_m4` about the bending axis, `support_start=pin`, `support_end=roller`, `idealization_confirmed=true`, and at least one `loads[]` entry with explicit `udl_n_per_m` and `factor`. | Each run evaluates one user-supplied combination. Self-weight, section properties, support conditions and factors have no defaults. |
| L20 | Persist missing or null engineering inputs as `insufficient_data` with sorted field paths such as `loads[0].factor`. Include `span_m` when usable IFC geometry is unavailable. Present but invalid inputs receive 422. Block numeric output whenever any required input is unresolved. | Zero is a legitimate load or factor. Absence and invalid values need distinct handling. |
| L21 | Use the closed-form Euler–Bernoulli solution with the existing dependencies. Store inputs and results in `analysis_runs` with method version `ss-udl-v1`. | The result can be reproduced from the saved assumptions and revision. |
| L22 | Keep the warning on every unqualified result surface. Any deflection reference is informational. | A reference comparison carries no pass/fail status or engineering approval. |

## C1 — solver and IFC span extraction (Codex, `agent/p19-codex-beam-analysis`)

Owned files are new `src/axiom/beam_analysis.py`, `src/axiom/extract/beam_span.py`, `tests/test_beam_analysis.py` and `tests/test_beam_span.py`. Nothing else.

- `solve_beam(span_m, e_pa, i_m4, support_start, support_end, loads)` is pure. Require finite positive span, E and I, the specified end supports, and finite nonnegative load magnitudes and factors. Reject non-finite results. Set `w = Σ(qᵢ × factorᵢ)`, `Rₐ = Rᵦ = wL/2`, `Mmax = wL²/8` and `δmax = 5wL⁴/(384EI)`. Return N, N·m and m. Moment and downward deflection maxima are at midspan.
- `extract_beam_span(ifc, beam)` accepts an already resolved `IfcBeam`. Return ordered model-space endpoints in metres, span and source `axis` or `body_extrusion`. Accept a single two-point `IfcPolyline` or `IfcIndexedPolyCurve` in `Axis`, 3D or `Curve2D` (local XY, z = 0), directly or inside one `IfcMappedItem` (mapping target applied); added after the real-model test, where Revit and ArchiCAD exports use these forms (`benchmarks/RESULTS-enterprise.md`). With no `Axis`, accept one direct `IfcExtrudedAreaSolid` in a `SweptSolid` `Body`, swept perpendicular to its profile plane. Compose the element placement and, for the body, the solid placement. Convert declared IFC length units once.
- Missing units or placement, degenerate or non-horizontal geometry, malformed or ambiguous `Axis`, and unsupported representations return a typed span-unavailable reason. When both sources are supported, require parallel axes and matching longitudinal end stations within 1 mm. QTO `Length`, placement origin and mesh bounds are excluded as span sources. The snapshot stores representation names and origin, while quantity geometry calculates volumes. [IFC extractor](../../../src/axiom/extract/extractor.py:111) · [QTO extraction](../../../src/axiom/extract/extractor.py:181) · [Geometry quantities](../../../src/axiom/quantities/geometry.py:17)

Known answers and regression cases:

- **6 m, 12 kN/m × 1.0, E = 200 GPa, I = 8 × 10⁻⁵ m⁴** gives **36 kN per end, 54 kN·m at midspan and 12.65625 mm downward**. Development tolerances are 1 N, 1 N·m and 0.001 mm. Also test explicit zero load, multiple factors and invalid inputs.
- Generated `clean.ifc` and `weird_units.ifc` contain `IfcBeam` B1 with a `Body` and no `Axis`. B1 spans **6.000 m** from `(0, 0, 2.75)` to `(6, 0, 2.75)` m. Extrusion depth is 6 in the metre fixture and 6000 in the millimetre fixture. Test both within `1e-6 m`. Add an in-memory `Axis` to cover the explicit-axis path and a conflicting axis to cover rejection. [Fixture factory](../../../tests/fixtures/factory.py:55)
- No IFC files are checked in directly under `tests/fixtures/`. The nested IDS fixtures `classification__pass-a_required_facet_checks_all_parameters_as_normal.ifc` and `classification__fail-a_required_classification_system_fails_if_no_match.ifc` each contain `IfcBeam` `#11` with no placement or representation. Both have **no derivable span**. Generated `no_geometry.ifc` B3 also has no derivable span despite `Qto_BeamBaseQuantities.Length = 6 m`. [IDS pass fixture](../../../tests/fixtures/ids/conformance/classification__pass-a_required_facet_checks_all_parameters_as_normal.ifc:18) · [IDS fail fixture](../../../tests/fixtures/ids/conformance/classification__fail-a_required_classification_system_fails_if_no_match.ifc:18)

Gate runs regression and known-answer tests first, then `uv run ruff check . && uv run ruff format --check . && uv run pytest -q tests/test_beam_analysis.py tests/test_beam_span.py`. Claude reviews C1 before integration.

## C2 — prerequisite, persistence, API, report and web (Claude, `agent/p19-claude-analysis-api`, after C1 merges)

- **Prerequisite.** In `src/axiom/repo/revisions.py`, make `load_element` return `None` for zero matches, the element for one, and raise a typed ambiguity error for two or more in the same revision. Remove the current first-row selection. Map ambiguity to `409 ambiguous_global_id` in element detail and analysis submission. Preserve controlled errors for the existing browse and copilot callers. Before extracting span, also check the stored IFC for duplicate matching `IfcRoot` IDs and verify the STEP ID and class. A collision found in the worker produces a rejected run with `ambiguous_global_id`. Test same-class and mixed-class duplicates, plus the same GUID in different revisions. [Current lookup](../../../src/axiom/repo/revisions.py:178)
- **Migration `0021`** follows `0020`. Add `analysis_runs` in `repo/tables.py` and `repo/analysis.py` with revision FK, IFC hash, beam GUID and nullable resolved STEP ID, actor, timestamp, method version, input JSON, geometry provenance, outcome, missing paths, reason and nullable result. Persist a terminal outcome transactionally. Outcomes are `done`, `insufficient_data` and `rejected`. Handle execution failures through the existing job error path.
- **Service and API.** Add `services/analysis.py` and `api/analysis.py`. Follow `Accepted` and the clash worker pattern. `POST /api/v1/revisions/{revision_id}/analysis-runs` takes `beam_global_id` and the L19 inputs and returns `202 {job_id}` for an accepted evaluation. Missing engineering fields can reach the worker under L20. Unknown revision or element returns 404, an identified non-beam returns 422 and an ambiguous indexed GUID returns 409. The registered `analysis` job returns `{analysis_run_id}` through `GET /api/v1/jobs/{job_id}`. Resolve job and run authorization from the pinned revision in `repo/scope.py`. [API job pattern](../../../src/axiom/api/routes.py:359) · [Job allowlist](../../../src/axiom/services/jobs.py:9) · [Authorization scope](../../../src/axiom/repo/scope.py)
- **Read and display.** Add revision-scoped run history, `GET /api/v1/analysis-runs/{run_id}` and a standalone HTML report at `GET /api/v1/analysis-runs/{run_id}/report`. Editors and owners submit, project viewers read, and outsiders receive 404. A revision analysis panel lets users select a beam, inspect axis and span and confirm the assumptions before relying on the output. The panel and report show inputs, units, revision, span source, method version, results or missing fields, and the required warning. Add en/ru/kk strings. Regenerate OpenAPI and web API types.
- **Checks.** `tests/test_api_analysis.py` covers migration, job dispatch, role and cross-project isolation for jobs, runs and reports, duplicate rejection, missing versus invalid input, historical revision pinning, warning and unchanged audit/MHI outputs. `apps/web/e2e/analysis.spec.ts` exercises a synthetic 6 m beam, the known-answer result, the warning in panel and report, and missing-input behavior. Include auth-on coverage.

## Acceptance

Repository gate is independent branch review, full backend lint, format and tests, web typecheck, unit tests and build, OpenAPI regeneration, and Playwright in both projects. Claude integrates in order and releases only to private `origin` after the applicable gates pass.

| Owner gate | Proposed default |
|---|---|
| Jurisdiction and intended use | Kazakhstan pilot context, limited to internal preliminary screening. No jurisdictional code check. **owner to confirm** |
| Units | SI at the API and solver boundary. Display m, GPa, m⁴, kN/m, kN, kN·m and mm with explicit labels and conversions. **owner to confirm** |
| Deflection reference | Show L/250 as an informational reference only, 24 mm at 6 m, without a verdict or a default load combination. **owner to confirm** |
| Who qualifies | A named independent structural engineer qualified for the selected jurisdiction. Implementation proceeds unqualified (owner, 2026-11-21); the engineer approves case, assumptions, reference software and tolerances before the warning may be removed. **owner to confirm** |

Before the warning is removed, record the engineer’s independent hand calculation and trusted-software comparison, including tool version, exact inputs, expected and observed outputs, tolerances, reviewer and date. Software or scope qualification grants no automatic approval of individual runs.

## Gate evidence

Codex ran out of quota after drafting the C1 tests (2026-11-21); Claude implemented C1 and C2.

- **C1** `8cfca19`: `beam_analysis.py` (`ss-udl-v1`) and `extract/beam_span.py`; 38 scoped tests incl. known answer 36 kN / 54 kN·m / 12.65625 mm and B1 span 6.000 m in `clean` and `weird_units` (mm).
- **C2** `0c81052` (duplicate GlobalId → 409), `fe4860f` (migration 0021 `analysis_runs`, API, job kind `analysis`, HTML report, role/scope wiring), `05ea130` (Explorer beam-check panel for IfcBeam, en/ru/kk, e2e auth-off known answer + auth-on viewer 403).
- **Independent review** (Opus code-reviewer): approve, no critical/high. MEDIUM fixed: Axis/Body 1 mm agreement was compared in model units (1 µm in a mm file); now in metres, with a mm-file regression test.
- **Readings recorded (review LOWs):** `idealization_confirmed=false` and `loads=[]` mean "not confirmed / none given" and are stored as `insufficient_data`, not 422; numeric output stays blocked either way. The web form takes I in cm⁴ (section-table convention) and converts to m⁴; the API stays SI.
- Integrated private-main checks: see the merge commit (ruff, pytest, web typecheck/test/build, Playwright auth-off + auth-on).
- **Still open (owner):** scope rows marked "owner to confirm" above, and the independent engineer's benchmark before the warning may be removed.

## Known limits (beam audit 2026-12-22, deferred)

- Continuous beams, overhangs and intermediate supports are not detected; only the idealization checkbox guards them (audit MEDIUM-1).
- Deflection uses the factored ULS loads unless SLS factors are entered, so δ/limit can mix limit states (MEDIUM-3).
- IFC material reading is narrow: only `Pset_MaterialMechanical.YieldStress` and `YoungModulus`; IFC4 `Pset_MaterialSteel` and IFC2X3 `IfcMechanical*` properties are not read (MEDIUM-5).
- Arbitrary profiles are not checked for self-intersection or voids outside the outline (MEDIUM-6).
- Unsymmetric sections are refused using the profile's own Ixy; a symmetric section rolled off its principal axes is still computed about the horizontal axis (HIGH-1 remainder).
- The material is a user declaration (`material_class`); it is not read from the IFC material category. Only steel gets σ/f_y.
