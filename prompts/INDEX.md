# Axiom evolution execution queue

Read [orchestration](AGENT_ORCHESTRATION.md), [roadmap](../docs/roadmap.md), [architecture](../docs/architecture.md), and [two-agent workflow](../docs/agent-workflow.md) first. Each prompt is a bounded stage with an evidence gate. Work in separate worktrees; update status only after the gate is met.

| ID | Work | Depends | Status |
|---|---|---|---|
| P15 | Evidence-grade audit (D-54) | P14 | technical work integrated; BCF app import and outside pilot **pending** (docs/p15/) |
| P16 | [Governed requirements](P16-governed-requirements.md) ([contract](../docs/p16/contract.md)) | P15 | done 2026-11-19 (gate evidence: [contract §6](../docs/p16/contract.md#6-gate-result-2026-11-19)); live copilot accuracy/cost **not measured** (no billed run) |
| P17 | [Controlled IFC edits](P17-controlled-edits.md) | P16 | done 2026-11-20 ([docs/p17/contract.md](../docs/p17/contract.md) §6) |
| P18 | [Coordination and team deployment](P18-coordination-deployment.md) | P17 | done: first slice 2026-11-20 ([contract](../docs/p18/contract.md) §10), P18b clearance + auth-on e2e 2026-11-21 ([contract-b](../docs/p18/contract-b.md)); external-app BCF import and ru/kk review **pending** (owner) |
| P19 | [Analysis, concept BIM and digital twin](P19-engineering-concept-twin.md) | P18 | R7 first slice integrated ([docs/p19/r7-contract.md](../docs/p19/r7-contract.md)); R6 first slice (bounded beam check `ss-udl-v1`, "Not for design") integrated 2026-11-21; open: Revit acceptance, ru/kk review, engineer benchmark; R8 not started (needs an asset owner) |
| — | Real-model run: 23 enterprise IFCs, 5 defects fixed ([results](../benchmarks/RESULTS-enterprise.md), [assessment](../docs/assessment/2026-11-21-real-models.md)) | P19 | done 2026-11-21 (5a60240); trackpad navigation fixed |
| P20 | [Real-model hardening](P20-real-model-hardening.md): clash triage, gate calibration, beam inputs from IFC, federated viewer, georef offsets | real-model run | wave 1 merged (C1a clash backend `e5ddf7d`, C2 gate `2c51395`); **Wave 2 in progress: F1 Codex follow-ups and C1b clash web in parallel, F1 merges first** ([contract](../docs/p20/contract.md)); C2 owner Q1–Q3 open in [c2-corpus.md](../docs/p20/c2-corpus.md); C3/C5/C4/C6 queued |

P19 contains separate R6–R8 projects. The plan in docs/p19/plan.md lists each first slice and the owner decisions that block it.
