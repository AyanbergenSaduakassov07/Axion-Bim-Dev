# P23 wave 1 contract — engineering truth (frozen 2026-11-30)

Source: [P23 prompt](../../prompts/P23-standards-engine.md), [expert panel](../assessment/2026-11-30-expert-panel.md),
[standards plan](../standards/plan.md). Lead: Claude (contract, review, serial merge, push). Base: `main` at this commit.

Wave 1 fixes the trust problems that need no outside documents. Every task:

- works in its own worktree `../axiom-bim-dev-p23-<task>` on branch `agent/p23-<worker>-<task>`;
- edits only the files it owns below; anything else goes in its report as a request;
- keeps `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` green (never `ruff format .`; format only touched src/tests files);
- regenerates the OpenAPI schema after an API change: `uv run python scripts/export_openapi.py && (cd apps/web && npm run gen:api)`;
- adds a known-answer test for each behaviour it changes;
- commits on its branch; never merges, pushes or touches `main`;
- writes no requirement without a cited source (`pending_source` when unknown).

Test models: `../axiom-bim/demo/models/` (`Ifc4_Revit_STR.ifc`, `Ifc4_Revit_MEP.ifc`, `Clinic_Structural.ifc`,
`Clinic_Architectural*.ifc`). They are outside git: tests use small synthetic IFC fixtures built with ifcopenshell; real models
are only for the gate run in the report.

## T1 — Q1 quantities trust (Codex) — EX-01, EX-08, EX-10

Owns:

- `src/axiom/quantities/**` and `src/axiom/services/quantities.py`;
- `quantities_cmd` / `_print_quantities` in `src/axiom/cli.py`;
- the quantities API row schema;
- `apps/web/src/pages/Quantities.tsx`;
- new `tests/test_quantities_trust.py`.

Behaviour:

1. Every quantity row is plausibility-checked, not only the first volume:
   - Gross ≥ Net for the same quantity pair;
   - a Qto volume beyond ×2 or below ×0.5 of the element's geometry volume, when geometry is available;
   - a Qto area > 10 × geometry surface proxy, or an area per element above 10,000 m² for beams, columns or members.

   Each rule is a named constant with a one-line why.
2. Failing rows carry `suspect: true` and `suspect_reason`. Totals leave them out by default (`--include-suspect` puts them back). The CLI marks them `!`. The web shows a "suspect" tag with the reason as a tooltip. QTO-002 also flags these, so they reach findings.
3. When a model has no Qto sets and `--geometry` is off, the CLI prints `no Qto sets in model; rerun with --geometry` instead of an empty table.
4. Rebar mass: IfcReinforcingBar (+ IfcReinforcingMesh) mass in kg, from declared mass when present. Otherwise geometry volume × the material's declared density, falling back to 7850 kg/m³ (a stated assumption, labelled in output). Grouped by grade/diameter when those attributes exist.

Gate (report): `axiom quantities Ifc4_Revit_STR.ifc --by class --geometry` flags the 146,939.89 m³ slab GrossVolume and the 65,668,407 m² beam GrossSurfaceArea rows. Clinic_Structural shows rebar mass.

## T2 — Q4 withdrawn event (Codex) — EX-04

Owns:

- `src/axiom/revision/regression.py`;
- `src/axiom/repo/tables.py` (comment only, plus a migration if a constraint exists);
- event labels in `src/axiom/i18n.py`;
- `src/axiom/copilot/tools.py`;
- the compare printer in `src/axiom/cli.py`;
- `apps/web/src/pages/ComparisonView.tsx`, `apps/web/src/i18n*.ts` and their tests;
- the API schema;
- a new test in `tests/`.

Behaviour: a finding whose element no longer exists in the head revision gets event `withdrawn`, not `resolved`. This uses the existing diff and alias matching, so an element that was re-exported and matched to its predecessor stays on its own path. `withdrawn` is kept out of every "resolved" count and KPI, and is shown separately in the CLI, the API, the web (en/ru/kk) and the copilot tool.

Gate (report): `axiom compare` on Clinic_Architectural A → revB shows 50 withdrawn and 0 resolved (where the panel saw 50 resolved).

## T3 — S0-a + Q2 gate and score truth (Claude) — owner decision, EX-02, EX-05, EX-06

Owns:

- `src/axiom/score/**`;
- the score config under `src/axiom/config/`;
- reading `src/axiom/rules/provenance.py`;
- `src/axiom/services/audits.py`, only where it calls score;
- new `tests/test_gate_truth.py` and `tests/test_mhi_honest.py`.

Behaviour:

1. **Gate.** A fail from a rule whose provenance is `project_rule` or `heuristic` never rejects the delivery. Its "Axiom guidance" findings stay visible and count as comments: they can produce `accepted_with_comments`, never `rejected`. Blocking sources are unchanged:
   - ISO 16739 schema;
   - `ifc_spec` rules;
   - IDS;
   - the score floor, which stays until the owner retires MHI from the gate.

   Record the change in the gate docstring as an owner decision of 2026-11-30.
2. **MHI honesty.** Two changes, with the config version bumped to `2026.11-4`:
   - warnings count in the denominator: s_i = passed / (passed + failed + warnings);
   - each dimension reports `applicable_elements` and `model_elements`, and the result reports `entity_coverage`, the share of model elements that at least one rule applied to.

   When entity_coverage is below 50 %, the MHI is labelled `partial`. This label is a string the UI and CLI show next to the number.
3. Update the existing score and gate tests for the new numbers, and list the expected deltas in the report.

Gate (report):

- Clinic_Structural classification is no longer "redistributed/no penalty";
- Revit_STR classification is no longer 100;
- Revit_MEP and the IFC4X3 bridge show entity_coverage, labelled partial where it is low;
- no real export is rejected only because of a `project_rule` fail.

## T4 — Q3 + Q6 IDS version and CLI output (Claude) — EX-03, EX-09

Owns:

- `src/axiom/ids/**`;
- the `audit` command output in `src/axiom/cli.py`;
- `examples/ids/*.ids`;
- new `tests/test_ids_version_mismatch.py` and `tests/test_cli_audit_summary.py`.

Behaviour:

1. When every IDS specification is not_applicable because of `ifcVersion`, the audit says `IDS targets IFC4; model is IFC2X3 — no requirement was checked`. This reaches the IDS result (`reason`), the CLI and the report, and `ids_not_evaluated` stays.
2. Example IDS files declare `IFC2X3 IFC4 IFC4X3_ADD2` where every property they use exists in each version. Walls use an enumeration of IFCWALL and IFCWALLSTANDARDCASE, as in `standards/kz/`.
3. `axiom audit` prints a summary by default: totals, MHI, gate, and the top 10 rules by open findings. `--findings` prints the full table, with the merged column header fixed.

Gate (report): `axiom audit Clinic_Structural.ifc --ids examples/ids/structural-basic.ids` evaluates specs or explains the mismatch, and Revit_STR's default output is under 60 lines.

## Merge order and overlaps

T3 → T4 → T1 → T2. `src/axiom/cli.py` is shared by T1, T2 and T4, but each task owns a different function, so the lead resolves those conflicts at merge. T2's and T1's API schema changes are regenerated after each merge.

## Wave 2 (contract after wave 1 merges)

- S0-b: source and clause on findings, reports and the certificate.
- S0-c: pack resolver (jurisdiction × object × stage), with the pack hash in the certificate.
- Q5: stage required at upload.
- Q9: georeference.
- S0-d: landing vision labels.

Wave 3: Q7 clash depth, Q8 beam limits, S3 BCF import. S1 waits on the СП РК texts.
