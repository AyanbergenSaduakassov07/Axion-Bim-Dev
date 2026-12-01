# P23 wave 4 contract — bSI validation rules, beam reasons, large-model benchmark (frozen 2026-12-01)

Same rules as [wave 1](contract.md): one worktree per task, owned files only, known-answer tests, green CI (`uv run ruff check . && uv run ruff format --check . && uv run pytest -q`), lead merges.
Base: `main` at the commit that adds this file.
Cross-review: Codex reviews T17 (Claude); Claude reviews T18 and T19 (Codex). Nobody reviews their own work. The lead merges in the order T18 → T19 → T17.

## T17 — S2 buildingSMART validation rules (Claude)

Source: [buildingSMART/ifc-gherkin-rules](https://github.com/buildingSMART/ifc-gherkin-rules), MIT, pinned at `893f8275049b8960c3ce0c7379b4b57aefeaa8f9`.

Owns: `src/axiom/rules/bsi.py` (new), registration of those rules (one import or list line in the rule registry), `tests/test_rules_bsi.py` (new), the `standards/` entry or rule metadata that cites the source, and `docs/standards/plan.md` S2 row status.

1. Port these rules from `features/rules/` at the pinned commit: PJS000, PJS001, PJS002, PJS003, PJS101, SPS001, SPS002, SPS004, SPS005, SPS007.
   - Read each `.feature` file first. Each Axiom rule implements only what that file states, for the schemas it names.
   - A rule that needs a geometry kernel or a feature you cannot implement exactly is listed in the report as skipped, with the reason. It is never approximated.
2. Each rule's id is the bSI id (for example `bSI-PJS003`). Its source cites the feature path, the commit sha and the licence, using the same provenance fields wave 2 T5 added.
3. Severity follows bSI: an `@E` (error) outcome is an error, `@W` a warning.
4. Each rule has a known-answer test: one passing synthetic ifcopenshell model and one failing model.
5. Report the counts on the corpus models in `AXIOM_CORPUS_DIR` (Clinic, Schependomlaan, Revit STR), before and after.

## T18 — beam reasons and BCF upload e2e (Codex)

Owns: `src/axiom/beam_inputs.py` (reason paths only), `src/axiom/services/analysis.py` (reason pass-through only), `tests/test_beam_inputs.py` or the existing beam test file, `apps/web/e2e/bcf-import.spec.ts` (new).

1. Every beam that cannot be evaluated gets a non-empty reason shown to the user. Today `_load_section` and `_beam_profile` return `None` without one, so 36 Revit STR beams show an empty reason. Cover at least: no profile found, profile type not AREA, no project length unit, a malformed profile (missing dimension), non-positive section properties, and a beam that is not horizontal (the 2.5° tolerance stays as is).
2. Reasons are short English strings kept as named constants, in the same style as `CURVED_REASON`.
3. A unit test for each reason.
4. A Playwright spec for the BCF upload control on the Quality page: upload a BCF zip (build it in the test from an export, or use an existing fixture) and see the imported topic appear. Codex cannot bind localhost; write the spec and the lead runs it.

## T19 — EX-11 large-model benchmark (Codex)

Owns: `scripts/bench_large.py` (new), `docs/benchmarks/large-models.md` (new), `tests/test_bench_large.py` (new, small sizes only).

1. The script builds a synthetic IFC of a target size (`--target-mb 50|200|500`) by repeating a realistic storey of walls, slabs, columns, beams and doors with property and quantity sets. It is deterministic, given a seed.
2. It runs the same steps as an upload: schema validation, audit (rules + MHI), quantities. For each step it records wall time and peak RSS. The job runner's `RLIMIT_AS` cap is applied the same way as in `jobs/runner.py`, so a run that would fail in production fails here too.
3. It writes a JSON result and appends a row to the markdown doc.
4. The test runs the script at ~1 MB and checks the JSON shape. Big runs are not part of CI; the lead runs 50/200/500 MB and records them.
5. No changes to production code. If a step cannot run at 500 MB, the doc says so with the numbers.

## Open for the owner

- (filled at merge)
