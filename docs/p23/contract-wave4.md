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

- **bSI severity (T17).** Implementer-agreement rules (`@E`) fail at high severity; industry-practice rules (PJS101) are warnings at medium. Confirm before the gate treats bSI findings as blocking.
- **SPS002 scope.** Spatial classes with no row in the composition table (for example IfcSpace children) are `not_applicable`, not passes.
- **Scoring 2026.12-1.** `bSI-SPS*` counts toward spatial integrity and `bSI-PJS*` toward model consistency, so pass counts move on every model with an IFC file. The demo golden MHI did not change.
- **Schema timeout (T20).** The validator timeout is now 1.5 s/MiB (floor 120 s), capped so ingest and the audit still fit the 900 s job (`AXIOM_JOB_TIMEOUT_S`). The cap binds above about 430 MiB; at the measured 0.73 s/MiB (500 MiB in 367 s) validation still finishes up to about 650 MiB. Larger files need a higher job limit or get an incomplete audit.
- **Memory cap.** Proven on Linux aarch64 with `RLIMIT_AS` = 8 GiB enforced: the 500 MiB model ingests at a 6.0 GB peak and completes.
- **Alignment rules (T21).** 17 IFC4X3 alignment rules ported (ALB002–004, ALB010, ALB012, ALB015, ALB030–032, ALS004–008, ALS011, ALS012, ALS015); all 97 upstream fixtures for them agree with bSI. Skipped: activation-only ALB000/ALS000/AXG000/VRT000, disabled ALB005, layout-to-geometry ALB021–023/ALS010 and curve continuity ALS016–017 (need curve evaluation). Scoring 2026.12-2 maps `bSI-ALB*` to spatial integrity and `bSI-ALS*` to geometry integrity.
- **bSI parity (S2).** All 189 labelled bSI test files for the 25 ported rules agree with bSI (92 project/spatial, 97 alignment). Re-run with `AXIOM_BSI_RULES_DIR=<checkout at the pinned sha> uv run pytest tests/test_bsi_parity.py`.
- **Upstream quirk kept for parity.** SPS002 checks only the first aggregation per direction, like the bSI step code, so a wrong aggregation after a correct one is not reported (bSI's own `pass-sps002-correct_spatial_breakdown.ifc` relies on this).

## T20 — schema validation timeout scales with file size (Codex, added 2026-12-01)

Source: T19 benchmark (`docs/benchmarks/large-models.md`): schema validation takes ~0.75 s/MiB and times out at 120 s from 200 MiB, so large audits are always incomplete.

Owns: `src/axiom/schema_check.py`, its tests, `docs/benchmarks/large-models.md` (new row).

1. The validator timeout is `max(120 s, SECONDS_PER_MIB × file size)`, with `SECONDS_PER_MIB = 1.5` (2× the measured rate), named constants. It never exceeds the job budget: cap it at `job_timeout_s − 120 s` so ingest and the rest of the audit still fit, and leave the 120 s floor intact.
2. When the cap binds, the not-evaluated reason says the file is too large for the configured job time limit and names `AXIOM_JOB_TIMEOUT_S`.
3. Unit tests for the floor, the scaling and the cap (no real large file).
4. Re-run `scripts/bench_large.py --target-mb 200` and append the row; the lead runs 500.

## T21 — bSI alignment rules for IFC4X3 infrastructure (Codex, after T17 merges)

Source: same pinned ifc-gherkin-rules commit. Answers EX-06 (IFC4X3 bridge scored with no infrastructure checks) with sourced rules only.

Owns: `src/axiom/rules/bsi_alignment.py` (new), registration beside T17's `BSI_RULES`, `tests/test_rules_bsi_alignment.py`, the scoring-config line for the new ids.

1. Read every feature under `features/rules/ALB`, `ALS`, `AXG` and `VRT` (alignment) at the pinned commit. Port those that need no geometry kernel, using T17's module as the pattern (ids, provenance, severity mapping, `not_applicable` on an empty population, per-relationship error handling).
2. Skipped rules are listed with the reason; nothing is approximated.
3. Passing and failing synthetic IFC4X3 model per rule.
