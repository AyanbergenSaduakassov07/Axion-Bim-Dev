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

- (filled at merge)
