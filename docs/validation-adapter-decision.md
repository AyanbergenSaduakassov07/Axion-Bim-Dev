# Validation adapter decision (P15 Task 4)

Date: 2026-11-16 · Status: adapter chosen and built (`src/axiom/conformance.py`); audit/job integration waits for Tasks 2–3.

## Decision

Use the already-pinned `ifcopenshell.validate` (ifcopenshell==0.9.0.post1, LGPL-3.0-or-later, an existing dependency) in a spawned, time-limited worker. Run the schema layer and EXPRESS rules by default. Do not use `simple_spf` as a layer. Do not run buildingSMART Gherkin rules in P15.

`validate_file(path, *, timeout_s, express_rules=True) -> ConformanceResult`. Direct calls reuse `jobs.runner._execute`. Inside a daemonic job, a supervised subprocess enforces the same validator timeout and memory limit, using a temporary JSON result file to isolate native stdout. Timeout kills and waits for the validator; a crash produces an error. RLIMIT_AS applies where the OS supports it.

The adapter retains at most 500 assertion examples. A truncated result adds a model-level `insufficient_data` finding alongside the known failures: completeness remains false and omitted defects cannot be reported as resolved.

## What a result claims

| Status | Meaning | Layers checked |
|---|---|---|
| completed, 0 assertions | No violation found in the checked layers. Not "valid IFC". | schema (+ express_rules) |
| completed, N assertions | Violations, each with rule, layer, STEP id, GlobalId when the instance is an IfcRoot | same |
| unsupported | Schema not known to IfcOpenShell | none |
| error | Timeout, crash, missing file, exception | none |

Always listed as not checked: `strict_step_syntax`, `buildingsmart_normative_rules`, `industry_practice`. Schema-only runs also list `express_rules`.

Layer contents: **schema** covers header, entity and attribute types, cardinalities, inverses, IfcRoot.UR1 (GlobalId unique across all roots) and GlobalId encoding. **express_rules** covers where rules, global rules and simple-type rules (EXPRESS functions).

## Spike evidence (local Apple Silicon, 2026-11-16)

| Case | Schema only | + EXPRESS | Note |
|---|---|---|---|
| Synthetic clean | 0.01 s, 0 | 0.8 s, 0 | |
| Malformed STEP (extra parenthesis) | 217 issues | 217 | tolerant parser, confusing messages, but never clean |
| `FILE_SCHEMA(('IFC5'))` | 1 "Unsupported schema" | 1 | mapped to status unsupported |
| Duplicate GlobalId wall/storey | 1 (IfcRoot.UR1) | 1 | |
| Duplicated quantity in a set | 0 | IfcUniqueQuantityNames | EXPRESS only |
| Ifc4_SampleHouse (2.3 MB) | 0.5 s, 15 | 1.8 s, 43 | |
| Ifc2x3_Duplex (2.4 MB) | – | 1.1 s, 0 | |
| Ifc4_Revit_STR (11 MB) | 1.9 s, 0 | 5.0 s, 9 | EXPRESS finds what schema misses |
| Clinic_Structural (19 MB) | – | 7.5 s, 3 | |
| Clinic_HVAC (27 MB) | – | 10.0 s, 127 | |
| chesapeake bridge 4x3 (26 MB) | – | 12.4 s, 0 | |
| Ifc4_Revit_MEP (29 MB) | – | 11.6 s, 149 | |
| Schependomlaan (49 MB) | 7.0 s, 1 | 16.0 s, 3941 | peak RSS 456 MB |

`simple_spf` strict parse: SampleHouse 4.7 s; Schependomlaan 137.6 s and 4.2 GB RSS. It pinpoints malformed STEP (line/column), but its cost is out of proportion, and the tolerant parser already prevents a clean result on a broken file. Rejected as a default layer; `strict_step_syntax` stays declared not checked.

EXPRESS rules cost 2–3× the schema layer and stay ≤16 s and <0.5 GB on every demo model, so they are on by default. A 120 s timeout leaves 7× headroom over the worst case measured.

## Rejected or deferred

- **buildingSMART Gherkin rules** (github.com/buildingSMART/ifc-gherkin-rules, used by validate.buildingsmart.org): conflicting dependency pins and Django coupling (see docs/P15_EVIDENCE_AUDIT_RESEARCH.md). Revisit only as a pinned optional subprocess with its own environment, after checking the license of each submodule and fixture.
- **Hosted buildingSMART validation service**: uploads the IFC to a third party. Ruled out by "no external IFC transmission".
- **simple_spf**: see above.

## Open for integration (after Tasks 2–3 merge)

- Call from the pipeline job, store the result on the job before ingestion, so a file that fails to ingest still keeps its parse evidence.
- Map `error`/`unsupported` to an incomplete required check; any assertion in a checked layer blocks acceptance. Grouping per (rule, GlobalId) for stable finding identity, as on branch `agent/p15-schema-validation`.
- Only the first 500 assertions are kept (`assertions_total` keeps the true count). Messages are truncated to 400 characters.
- RLIMIT_AS is ignored on macOS; there the timeout is the only bound.
