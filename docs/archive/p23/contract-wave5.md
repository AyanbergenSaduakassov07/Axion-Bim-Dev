# P23 wave 5 contract — remaining buildingSMART validation rules (frozen 2026-12-01)

Same rules as [wave 1](contract.md): one worktree per task, owned files only, known-answer tests, green CI (`uv run ruff check . && uv run ruff format --check . && uv run pytest -q`), lead merges.
Base: `main` at the commit that adds this file. All four tasks are Codex; Claude (lead) reviews each and merges T22 → T23 → T24 → T25.

Goal: close S2 for every bSI rule that needs no geometry kernel. Source: [buildingSMART/ifc-gherkin-rules](https://github.com/buildingSMART/ifc-gherkin-rules), MIT, pinned at `893f8275049b8960c3ce0c7379b4b57aefeaa8f9`, checked out locally for workers (path in the task prompt).

## Rules for every task

1. Read each rule's `.feature` and its step code in `features/steps/` before porting it. Port only what they implement, for the schemas they name.
2. Follow `src/axiom/rules/bsi.py` (T17) and `src/axiom/rules/bsi_alignment.py` (T21): id `bSI-<ID>`, provenance (feature path, sha, licence), severity from the feature tags, `not_applicable` on an empty population or another schema, an unset reference never raises, one rule's crash never hides another rule's results.
3. A rule never raises on a schema that lacks its entities: it returns `not_applicable`.
4. Each ported rule has a passing and a failing synthetic model in the task's test file.
5. **Parity gate:** add the ruleset to `ALL_RULES` in `tests/test_bsi_parity.py`, then run `AXIOM_BSI_RULES_DIR=<checkout> uv run pytest -q tests/test_bsi_parity.py`. Every bSI test file for the rules you port must agree with its label. A rule that cannot agree is not ported; the report says why.
6. Register the ruleset in `run_bsi` (`src/axiom/rules/bsi.py`, one line) and map its ids in `src/axiom/score/config/default.yaml`. Do not bump the config version: the lead bumps it once after T25.
7. Skip `*000` activation-only rules, rules tagged `@disabled`, and rules that need a geometry kernel (self-intersection, planarity, closed shells). List every skipped rule with its reason.
8. Data copied from `features/resources/` goes under `src/axiom/rules/data/bsi/` with a README naming the source path, sha and MIT licence.

Shared lines (`ALL_RULES`, `run_bsi`, `default.yaml`) will conflict between tasks. The lead resolves them at merge; do not work around them.

## T22 — georeferencing (Codex)

Owns: `src/axiom/rules/bsi_georef.py`, `tests/test_rules_bsi_georef.py`, plus the shared lines above.
Rules: GRF001, GRF003, GRF004, GRF005, GRF006, GRF007, GRF008. Feeds Q9 (georef); do not change the existing georef code (`src/axiom/rules/coord_rules.py`, `src/axiom/coordination.py`).

## T23 — header, typing and element semantics (Codex)

Owns: `src/axiom/rules/bsi_semantics.py`, `tests/test_rules_bsi_semantics.py`, plus the shared lines.
Rules: IFC101, IFC102, IFC106, OJT001, OJP001, BLT001, BLT002, BLT003, GRP001, SWE002, LIP002, MPD001.

## T24 — property and quantity sets (Codex)

Owns: `src/axiom/rules/bsi_psets.py`, `tests/test_rules_bsi_psets.py`, `src/axiom/rules/data/bsi/` (pset and qto definitions), plus the shared lines.
Rules: PSE001, PSE002, QTY001. Load the definitions the step code uses, per schema. Measure the audit-time cost on the Revit STR corpus model if `AXIOM_CORPUS_DIR` is set, and report it.

## T25 — representation and MVD scope (Codex)

Owns: `src/axiom/rules/bsi_representation.py`, `tests/test_rules_bsi_representation.py`, plus the shared lines.
Rules: GEM002, GEM003, GEM004, GEM011, GEM051, GEM052, GEM111, GEM112, GEM113, BBX001, IFC430, IFC431. Point comparisons use the model precision as the step code does. GEM002 and GEM011 are skipped if they need curve or solid evaluation.

## Open for the owner

- **Ported (29 rules, merged 2026-12-01).** T22 GRF001, GRF003, GRF006, GRF008 (`bsi_georef.py`); T23 IFC102, IFC106, OJT001, OJP001, BLT001–003, GRP001, SWE002, MPD001 (`bsi_semantics.py`); T24 PSE001, PSE002, QTY001 (`bsi_psets.py`, pinned pset/qto CSVs); T25 GEM002–004, GEM011, GEM051, GEM052, GEM111–113, BBX001, IFC430, IFC431 (`bsi_representation.py`). T25 GEM004/GEM052 were finished by the lead after Codex hit its usage limit.
- **Parity (S2).** All 492 labelled bSI test files for the 54 ported rules agree with their labels (303 new in wave 5: 21 GRF, 118 semantics, 67 PSE/QTY, 97 GEM/BBX/IFC43x).
- **Skipped, with reason.** GRF004, GRF005, GRF007: need pyproj's EPSG database, which is not a dependency (adding it is an owner decision). IFC101: its fail fixtures do not parse in the installed ifcopenshell, so parity cannot be shown. LIP002: needs the geometry kernel. Plus every `*000` activation-only and `@disabled` rule.
- **Upstream bug handled.** PSE001's step code calls `.strip()` on a property whose pinned definition has no data type and crashes; Axiom keeps checking the rest. Found on three IFC4 corpus models. Since 2026-12-02 that property's value check is `not_applicable` (no data type is defined, so no requirement applies); as `error` it left every gate on an IFC4 export with `Pset_*.Reference` undecided.
- **Score shift (scoring 2026.12-3).** `bSI-GRF*` → spatial integrity, the T23 ids per dimension in `default.yaml`, `bSI-PSE*`/`QTY*` → property completeness, `bSI-GEM*`/`BBX001` → geometry integrity, `bSI-IFC43[01]` → model consistency. Real exports now carry many bSI findings: Chesapeake (IFC4X3) 17,557 PSE/QTY fails (13,600 are Qto_ sets whose MethodOfMeasurement is not `BaseQuantities`) and 17,470 OJT001 fails; Archicad/Revit IFC4 exports 300–900 PSE/QTY fails each. These match bSI's own verdicts. Decide whether vendor `Qto_*` sets should weigh on the MHI or be advisory.
- **Audit time.** Measured on the 27 local corpus models (`demo/real/data/files`, `AXIOM_CORPUS_DIR` was unset): T23 is the slowest group at up to 3.3 s on a 62 MiB IFC2X3 model; T24 ≤ 0.3 s, T22 ≈ 0 s.
- **Test fixtures.** The synthetic clean model is now georeferenced (EPSG:32642, zero offsets) so GRF003 passes; georef tests use the `clean_local`/`weird_units_local` variants. `.gitignore` no longer hides `src/axiom/rules/data/`.
