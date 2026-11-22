# P20 — Real-model hardening

Goal: make the clash list, the delivery gate and the beam check usable on real enterprise exports. Source: the
expert critique in [docs/assessment/2026-11-21-real-models.md](../docs/assessment/2026-11-21-real-models.md);
data in [benchmarks/RESULTS-enterprise.md](../benchmarks/RESULTS-enterprise.md). Freeze a contract in
`docs/p20/contract.md` before branching; one worktree per task.

| Task | Deliverable | Gate |
|---|---|---|
| C1 clash triage (P0) | Model-pair selection, class ignore rules, grouping (storey/class pair/element), status workflow, run-to-run comparison, skipped-shape count and ids stored on the run | Schependomlaan run with design-vs-subcontractor pairs excluded and default ignore rules drops below 2,000 groups; known-answer fixtures unchanged |
| C2 gate calibration (P0, owner decides defaults) | Stage policy where exporter schema where-rule findings report but do not block at concept/design; blocking comes from IDS and project rules | Owner-approved policy; corpus rerun shows which revisions change and why; no missing-input check ever passes |
| C3 beam inputs from IFC (P1) | Derive I, E, A and self-weight from IfcProfileDef/IfcMaterial when present, with source shown; axis-offset handling reviewed | Known-answer tests on HEA/IPE profiles; user values still override; engineer reviews the tolerance (owner) |
| C4 viewer (P2) | Federated multi-model view, clash pair in 3D, section box, fit for long models | Playwright on Schependomlaan (6 models) and Chesapeake; trackpad navigation kept (done 2026-11-21) |
| C5 georeference offsets (P1) | Offsets between models in metres and degrees, base and survey points, on the coordination page | Revit ARC/STR shows the known ~290 km offset |
| C6 real-corpus regression | `scripts/real_models_demo.py` run as a manual pre-release check with a step and failure summary | 0 failed steps apart from the expected copilot 403 |

Order: C1 and C2 first (P0), then C3 and C5, then C4. C6 runs before every release. Do not commit IFC files.

Status (2026-11-22): C2 merged (`2c51395`), C1a clash-triage backend merged (`e5ddf7d`). C1 is not complete — C1b
clash web is next, scope frozen in [docs/p20/contract.md](../docs/p20/contract.md) §C1b. C2's owner questions
Q1–Q3 are open in [docs/p20/c2-corpus.md](../docs/p20/c2-corpus.md). C3/C5 freeze as Codex rows after C1b; C4
viewer after; C6 before release.
