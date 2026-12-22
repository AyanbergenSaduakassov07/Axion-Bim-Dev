# IFC audit module: done gate

`uv run python scripts/done_gate.py` evaluates the machine-checkable part of the done gate in
[roadmap.md](../roadmap.md) and the W62 plan. It prints one row per criterion with PASS, FAIL or
OWNER-BLOCKED and a reason. Exit code 1 only when a row is FAIL; OWNER-BLOCKED does not fail the run.
The script never runs the test suite.

| # | Criterion | PASS when | Owner-only? |
|---|---|---|---|
| 1 | Suite green marker | `.done-gate/suite-green` (gitignored) holds a commit that is the last code-touching commit (`src`, `tests`, `standards`, `scripts`, `apps`) or a descendant of it. Write it after a full green run: `git rev-parse HEAD > .done-gate/suite-green`. Stale or missing is FAIL. | No |
| 2 | README counts | Counts in `README.md` and `README.ru.md` (implemented/checkable clauses, documents, bSI rules, Axiom rules) equal `scripts/coverage_stats.py`. | No |
| 3 | `source_unavailable` has a draft label | Every register document with `status: source_unavailable` exists only while the register has `review_status: draft`. | No |
| 4 | Doctor preflight importable | `axiom.preflight.check_pilot` imports and `axiom doctor` is a registered command. | No |
| 5 | Pilot docs exist | `docs/pilot/runbook.md`, `docs/pilot/scope.ru.md`, `docs/pilot/done-gate.md`. | No |
| 6 | W62 §3 packages | Every table row is listed as implemented in the plan's status blockquote ("Packages #… are implemented") or on a line `Owner-blocked: #2, #5` added to the plan. Unmarked rows are FAIL, so the gate cannot pass by omission. | Marking a package owner-blocked is a lead decision |
| 7 | KZ specialist sign-off (G-10) | `review_status` of `norm-register.yaml` is no longer `draft`. Always OWNER-BLOCKED until then. | Yes |

Not covered here (owner or manual evidence, see W62 §4): unaided-engineer 10-minute run, 90 % remark
confirmation on real models, live Revit/Archicad round trip, ЭЦП, hosting and data-residency approval,
penetration test, public release OK.
