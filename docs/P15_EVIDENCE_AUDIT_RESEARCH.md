# P15 research — what each Axiom check proves (2026-11-16)

Branch `agent/p15-audit-research`, base `4742bb0`. Research only: no production code changed. Input to [P15](../prompts/P15-evidence-audit.md) and roadmap stage R1 ([roadmap](AXION_ROADMAP.md)).

**Legend.** **S** = source claim (docstring, rule `description`, README, DECISIONS, limitations). **V** = verified behaviour: read in code at `4742bb0`, covered by a named test, or reproduced by a probe in §4. A claim marked only S has not been checked.

## 1. Verdict

The finding pipeline is honest at the level of a single rule: missing inputs mostly give `not_evaluated`, rule crashes give `error`, and every finding carries GlobalId, rule id and version, expected, actual and evidence (V, `rules/engine.py:187`). The weak point is aggregation. The **acceptance gate can return `accepted` when almost nothing was evaluated** (V, probes P3 and P4). Several rules also check that an IFC attribute exists without checking that its content is usable (V, probes P1, P2 and P5).

Three highest-risk gaps:

1. **Gate ignores coverage (P4).** `score.gate.decide` takes the MHI score but not its coverage. With 95 % of results `not_evaluated`, the score is 100 and the decision is `accepted`. This directly breaks the R1 exit gate "no false pass for missing inputs".
2. **IDS counts as "checked" even when no specification applied (P3).** `services/gate.py:37` sets `ids_checked = audit.ids_hash is not None`. An IDS whose specs all target another schema yields only `not_applicable`; `ids_compliance` becomes null, its weight is redistributed, and the gate returns `accepted`.
3. **Presence checks pass on unusable data (P1, P2, P5).** GEO-001 passes a wall that has only an `Axis` curve (its description says "body representation"). QTO-001 passes a base quantity set whose values are all 0. GEO-002 misses a GlobalId shared between an element and a storey, because it only indexes `IfcElement`. Each produces a `pass` that the description does not justify.

## 2. Checks run

| Check | Command / method | Result |
|---|---|---|
| Full test suite in this worktree | `PYTHONPATH=src:. ../axiom-bim/.venv/bin/python -m pytest -q -p no:cacheprovider` (offline `uv run` failed: shapely wheel not in the uv cache, so the main checkout's venv ran the worktree source; `axiom.__file__` confirmed to resolve to this worktree) | 271 passed, 1 xfailed (the known IfcTester case, D-14) |
| Known-answer probes P1–P5 | scratch script outside the repo: builds the `clean` fixture, mutates one thing, runs `run_rules` / `run_ids` / `compute_mhi` / `decide` | all five suspected gaps reproduced (§4) |
| Schema validator probe | `ifcopenshell.validate.validate(f, json_logger(), express_rules=False)` on `clean` and on a duplicate-GlobalId copy | clean: 0 issues; duplicate GlobalId between wall and storey: reported (1 issue) |
| Code read | `extract/extractor.py`, `rules/{engine,builtin}.py`, `quantities/{plausibility,geometry}.py`, `ids/adapter.py`, `score/{mhi,gate}.py`, `score/config/default.yaml`, `services/{audits,gate,certificates}.py`, `certificate.py`, `findings.py`, `report/bcf.py` (header and structure) | basis of §3 |
| Web research | GitHub metadata and READMEs of `buildingSMART/validate` and `buildingSMART/ifc-gherkin-rules`; Validation Service developer guide 0.8.4 | §6 |

**Not run:** the buildingSMART Gherkin rules or the Validation Service itself (no clone, no Docker); `ifcopenshell.validate` with `express_rules=True`; any test on a real third-party IFC; any BCF import into BIMcollab, Solibri, Revit or ACC; the web app; the copilot. `src/axiom/revision/` and `report/bcf.py` were read only far enough to state their claims.

## 3. Evidence matrix

### 3.1 Extraction (`extract/extractor.py`)

| Aspect | Verified behaviour (V) | Missing-data behaviour (V) | Gap |
|---|---|---|---|
| Element scope | `f.by_type("IfcElement")` minus `IfcFeatureElementSubtraction`, `IfcVirtualElement` | spatial nodes, types, psets and relationships are not elements | every element rule, and GEO-002, sees only this set |
| Representation | `has_representation = bool(Representation.Representations)`; types recorded but unused by rules | no representation → `False` | representation identifier (`Body`, `Axis`, `Box`) is ignored |
| Quantities | simple physical quantities from `IfcElementQuantity`; value `None` skipped; unit via `get_property_unit` | null quantity dropped; **0 kept** | no plausibility on zero or negative values |
| Materials | `get_materials(el)`; only materials with a `Name` | unnamed material → treated as missing (conservative) | — |
| Placement | `get_local_placement` × length scale, rounded 0.1 mm | no placement → `None` | — |
| Units | `calculate_unit_scale` for lengths; per-quantity unit | no unit assignment → scale from library default | no rule reports missing or mixed units (AUDIT G3) |

### 3.2 Built-in rules (`rules/builtin.py`, ruleset hash = sha256 of `id@version`)

| Rule (v) | What it actually proves (V) | Source claim (S) | Required inputs | Missing data → status (V) | Test evidence | Gaps |
|---|---|---|---|---|---|---|
| GEO-001 (1) | element, or one aggregated part, has **any** shape representation | "Element has a body representation"; IFC `IfcProduct.Representation` | `IfcWall/Column/Beam/Slab/Member/Footing` (+ subclasses) | none → `fail` | `test_fixture_produces_exactly_its_expected_findings[no_geometry]`, `test_aggregate_parent_with_geometric_children_passes_geometry` | **P1**: Axis-only wall passes. Does not check that `Body` exists or tessellates |
| GEO-002 (1) | no two extracted `IfcElement`s share a GlobalId | "IfcRoot.GlobalId must be unique in the file" | elements | n/a | `[duplicate_guid]` fixture | **P5**: duplicates with spatial nodes, types, psets, rels not detected. Not a full `IfcRoot` check. Also emits one `pass` per unique id, so it inflates `model_consistency` counts |
| GEO-003 (1) | placement origin within max(1 km, 10× median distance) of median origin | "stray elements usually come from a wrong unit or copy-paste" (heuristic, no standard) | ≥3 placed elements | <3 → `not_evaluated` for all; no placement → `not_evaluated` | `test_an_element_far_from_the_rest_of_the_model_is_flagged`, `..._not_evaluated_without_enough_placements` | can only `pass`/`warning`; its passes enter `geometry_integrity` and dilute GEO-001 failures |
| SPA-001 (2) | element has a storey container (buildings) or any spatial container (IFC 4.3 facility) | `IfcRelContainedInSpatialStructure` | spatial structure | no storey and no facility → `not_evaluated` | `test_containment_not_evaluated_when_model_has_no_storeys`, `..._uses_facility_structure_...`, `[uncontained]` | does not check that the element lies within the storey's height range (AUDIT G7) |
| SPA-002 (1) | storey names unique; elevations distinct at 1 mm | `IfcBuildingStorey.Name/.Elevation` | storeys | no elevation → `not_evaluated`; no storeys → no results | indirect only (fixtures have clean storeys) | **no fixture with duplicate name or elevation** — no direct known-answer test |
| MAT-001 (1) | at least one named material associated (incl. type-inherited) | `IfcRelAssociatesMaterial` | `IfcColumn/Beam/Slab/Footing/Member` | none → `fail` | `[missing_material]` | presence only; material value is not checked against any list |
| MET-001 (2) | `Name` non-blank; aggregated parts `not_applicable` | `IfcRoot.Name` | `IfcElement` | blank → `fail` | `test_aggregated_parts_take_name_...` | no naming convention (AUDIT G3) |
| CLS-001 (2) | at least one classification reference | `IfcRelAssociatesClassification` | `IfcElement` | none → `warning` (by design, D-15) | `test_aggregated_parts_...`, fixtures | code value and system not validated; can never lower MHI (see 3.4) |
| QTO-001 (1) | at least one non-null quantity in a `Qto_*BaseQuantities` or `BaseQuantities` set | "IfcElementQuantity named Qto_*BaseQuantities with at least one quantity" | geometric classes | none → `fail` | `[missing_props]`, `test_missing_quantity_is_listed_not_zeroed` | **P2**: all-zero quantities pass. Does not check which quantities a class needs |
| QTO-002 (2) opt-in | declared Net/GrossVolume within ×2 of tessellated volume; flags ×10³/10⁶/10⁹ unit hints | D-12, from a real Revit export defect | geometry pass + volume quantity | no volume quantity → `not_applicable`; no or ~0 geometry → `not_evaluated` | `test_qto_002_*` (3 tests) | ×2 tolerance is a developer choice, not a standard; `ruleset_version` excludes it (only `geometry: true` flag records it) |

Engine (V): rule exceptions become `error` (`test_rule_exception_becomes_error_not_crash`); subclass applicability resolved from the file's schema (`test_subclass_check_resolves_every_supported_schema_name`). Only `fail|warning|error` become findings; `pass|not_applicable|not_evaluated` survive only as counts.

### 3.3 IDS (`ids/adapter.py`, IfcTester 0.9.0)

| Aspect | Verified behaviour (V) | Source (S) | Test evidence | Gap |
|---|---|---|---|---|
| Verdicts | IfcTester decides; adapter only maps | IDS 1.0 (buildingSMART), D-04, D-14 | `test_ids.py` (8 tests); conformance: 13 vendored buildingSMART cases, both outcomes per facet (`test_ids_conformance.py`) | IfcTester fails "optional attribute passes if null" (strict xfail). Only 13 cases of the suite are vendored |
| Input safety | XSD-validated; DOCTYPE rejected | — | `test_invalid_ids_is_rejected` | — |
| Wrong schema | spec → one `not_applicable` | D-14 | `test_cardinality_edges` | **P3**: all-wrong-schema IDS still makes `ids_checked` true at the gate |
| Zero applicable | `fail` if `minOccurs>0`, else `not_applicable` | D-14 | `test_cardinality_edges` | optional spec with zero matches leaves no trace in the score |
| Subtypes | exact-class entity facet → `warning` + one `not_evaluated` per skipped entity | D-12 | `test_subtype_coverage_gap_is_flagged` | — |
| Version | rule version = IDS sha256[:12]; IDS file stored content-addressed | D-14 | `test_clean_model_has_no_findings_and_versioned_rules` | IfcTester version is not recorded per audit |

### 3.4 MHI (`score/mhi.py`, config `2026.11-2`)

| Aspect | Verified behaviour (V) | Source (S) | Test evidence | Gap |
|---|---|---|---|---|
| Dimension score | `pass/(pass+fail)`; warnings, `not_evaluated`, `error` only lower coverage | D-15, PLAN §3 | `test_mhi.py` (10 tests) | warning-only rules (CLS-001, GEO-003) can raise a score or leave it null, never lower it. Classification weight is effectively "100 or absent" |
| Null dimension | weight redistributed, note added | D-15 | `test_empty_dimension_redistributes_weight_exactly` | a model with no structural classes is scored 100 on what remains, with only a note |
| Coverage | `(pass+fail+warning)/(+not_evaluated+error)` | D-15 | `test_not_evaluated_is_coverage_not_failure` | computed and stored but **not consumed by the gate** (P4) |
| Meaning | information quality, not safety | limitations §1 | text only | weights are developer defaults (AUDIT G13) |

### 3.5 Gate and certificate

| Aspect | Verified behaviour (V) | Source (S) | Test evidence | Gap |
|---|---|---|---|---|
| Decision | `rejected` on blocking fail or score < min; `undecided` if IDS unchecked or score null; else `accepted[_with_comments]` | D-36, docstring "never accepted when the score or IDS were not evaluated" | `test_gate.py` (5 tests) | **P3, P4**: `accepted` at 5 % coverage, and with an IDS that applied to nothing. The docstring promise holds only for "null", not for "almost nothing" |
| Live gate | recomputed per read from current waivers and policy | D-36 | `test_gate_endpoint_follows_policy_and_waivers` | — |
| Certificate | frozen payload + SHA-256 of canonical JSON; `verify` recomputes | D-42; module says "not a cryptographic signature" | `test_certificate.py` (2 tests) | proves only that the stored row was not edited through a path that skipped re-hashing; anyone with DB access can rewrite payload and hash. Payload omits coverage, IfcTester/IfcOpenShell versions and the finding list |

### 3.6 Reproducibility from stored versions

Stored per audit (V, `services/audits.py`): file sha256, `ruleset_version` (hash of rule ids and **manually bumped** versions), IDS hash and file, `geometry` flag, `engine_version`, full scoring config.

Gaps: `engine_version` is the package version, `0.1.0` at every commit so far, so it identifies no code state. A rule body edit without a version bump changes results under the same `ruleset_version`, and no test enforces the bump. Library versions (IfcOpenShell, IfcTester) are pinned in `pyproject.toml` but not stored per audit. Conclusion: findings reproduce from stored versions **only if** the checkout matches; there is no stored commit or lockfile hash.

### 3.7 BCF (`report/bcf.py`)

| Aspect | Verified (V) | Source claim (S) | Gap |
|---|---|---|---|
| Format | BCF 3.0 and 2.1 via `bcf-client` 0.9.0; one topic per open finding; topic GUID from identity key; GlobalId + `Tag` as `AuthoringToolId` | XSD-valid on all topics and viewpoints (release-check rows 17, 19) | — |
| Interop | `test_bcf.py` (10 tests) check structure and round-trip through the library | README: "issues open on the element in Revit add-ins, ACC, BIMcollab and Solibri" | **unverified**: release-check, user-test and DECISIONS all state it was never opened in any of those tools. The README sentence is a source claim with no evidence |
| Import | none | AUDIT G4 | one-way only |

## 4. Known-answer probes (run 2026-11-16, not committed as tests)

| # | Input (mutation of `clean` fixture) | Expected by the rule's description | Actual |
|---|---|---|---|
| P1 | first `IfcWall` keeps only an `Axis` `Curve2D` representation | GEO-001 `fail` (no body) | GEO-001 `pass` (16/16) |
| P2 | first `IfcColumn`: every base quantity set to 0.0 | QTO-001 should not pass unusable quantities | QTO-001 `pass` (16/16) |
| P3 | `edge.ids` with every `ifcVersion` set to IFC2X3, run on the IFC4 fixture | gate `undecided` (requirements not evaluated) | 4× `not_applicable`; `ids_compliance` null; score 100; gate **`accepted`** |
| P4 | counts `GEO-003: 95 not_evaluated`, `MET-001: 5 pass` | gate should not accept 5 % coverage | score 100, coverage 5 %, gate **`accepted`** |
| P5 | first `IfcWall.GlobalId` set to a storey's GlobalId | GEO-002 `fail` ("unique in the file") | GEO-002 `pass`; `ifcopenshell.validate` reports the duplicate |

Each probe is a candidate known-answer fixture for P15 (`tests/fixtures/factory.py` + `expected.yaml`, written failing first).

## 5. Result-contract delta for P15 (proposal)

What the existing `Finding`/`RuleMeta` lacks against the P15 contract:

- **Source per rule**: add `source` (e.g. `IFC4 IfcRoot.GlobalId`, `IDS 1.0`, `heuristic`) and `required_inputs`; mark heuristics (GEO-003, QTO-002 ×2) as such.
- **Coverage in the gate**: a policy `min_coverage` and a rule that an IDS with zero evaluated results counts as `ids_not_evaluated`.
- **Vocabulary**: the roadmap names `insufficient_data`, the code and CLAUDE.md use `not_evaluated`. Decide before coding; do not add a seventh status silently.
- **Reproducibility**: store commit SHA (or `uv.lock` hash) and IfcOpenShell/IfcTester versions per audit; add a test that fails when a rule body changes without a version bump (e.g. hash of the function source).
- **Rule fixes**: GEO-001 checks for a `Body` representation (or tessellation when the geometry pass runs); QTO-001 treats a quantity set with only zero values as `fail` or `warning`; GEO-002 is replaced or backed by schema validation over all `IfcRoot`.

## 6. buildingSMART validation as one bounded local layer

### What exists (S, read 2026-11-16)

| Component | Licence (GitHub metadata) | What it does | Runtime |
|---|---|---|---|
| `buildingSMART/validate` | MIT | Validation Service web app: syntax, schema, normative rules (Gherkin), bSDD (disabled in README) | Docker Compose: Postgres, Redis, Django backend, Celery worker, React frontend (+ Flower) |
| `buildingSMART/ifc-gherkin-rules` | MIT | Implementer Agreements and Informal Propositions as Gherkin features + Python steps on IfcOpenShell; sample files with expected outcomes | `behave`; CLI `python -m ifc-gherkin-rules <file.ifc>`; requirements pin numpy 2.2.6, shapely 2.1.1, Django 5.2.4, SQLAlchemy 2.0.42, pandas, pyproj, rtree, etc.; shared Django data-model submodule |
| `ifcopenshell.simple_spf` / `ifcopenshell.validate` | LGPL-3.0-or-later (already a dependency) | STEP syntax; schema validation (types, cardinality, inverse attributes, uniqueness, optional EXPRESS WHERE rules) | in-process, no new dependency (V: both import in 0.9.0.post1) |
| Hosted API `dev.validate.buildingsmart.org` | service terms not reviewed | same checks remotely | token by e-mail; **uploads the model** |

### Recommended bounded integration

1. **Layer 1, now (no new dependency):** run `simple_spf` + `ifcopenshell.validate` in the existing subprocess job runner, map each issue to a `Finding` with `rule_id = IFC-SCHEMA`, status `fail`, version = IfcOpenShell version. Probe shows it catches P5 that GEO-002 misses. Measure runtime on the large sample models before enabling `express_rules=True`.
2. **Layer 2, evaluate later:** run `ifc-gherkin-rules` CLI at a **pinned commit** in a **separate virtualenv** as a subprocess, parse its output into findings tagged with that commit. Do not import it into Axiom's environment: its pins (shapely 2.1.1 vs 2.2.0 pulled by IfcOpenShell 0.9.0.post1; Django) conflict with ours. Verify that its CLI runs without the Django database before committing to it.
3. **Do not** deploy the full Validation Service: five or six services for one check contradicts the local single-process design (target architecture: "integrate a bounded validator rather than its whole web application").
4. **Do not** use the hosted API by default: it sends the full IFC off the machine, against the confidentiality rule. Allow only behind explicit per-project consent, if ever.

### Licensing and deployment issues

- MIT code (validate, gherkin-rules): compatible with Axiom's MIT licence; keep the copyright notice in `NOTICE` if any file is vendored. Prefer running a pinned external checkout over vendoring.
- Gherkin sample IFCs: licence not separately verified. Assume repo MIT but check before copying any into `tests/fixtures`.
- IDS test cases already vendored under CC BY-ND 4.0: redistribution unmodified only. Do not edit them; derived cases must be written fresh.
- IfcOpenShell is LGPL: fine as an unmodified dynamic dependency (current NOTICE). Bonsai is GPL and must stay a separate tool (target architecture).
- Name use: report results as "checked with buildingSMART Gherkin rules @<commit>", never as buildingSMART validation, approval or certification.
- Version skew: the rules track IfcOpenShell builds; pin the rules commit to an IfcOpenShell version that both environments share, or record both versions per result.
- Runtime: geometry propositions (e.g. closed-shell checks) can be slow on large models. Needs a timeout per job and a `not_evaluated` result on timeout, never a pass.

## 7. Open questions for the integrator

- Which BCF tool counts as "the named target application" for R1 (BIMcollab Zoom, Solibri Anywhere, Revit + add-in, ACC)? Needs a machine with that tool; not doable from this worktree.
- `insufficient_data` vs `not_evaluated` (§5).
- Who runs the outside BIM-reviewer walkthrough, and on which non-public model?
