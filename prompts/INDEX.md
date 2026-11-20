# Axiom evolution execution queue

Read [orchestration](AGENT_ORCHESTRATION.md), [roadmap](../docs/roadmap.md), [architecture](../docs/architecture.md), and [two-agent workflow](../docs/agent-workflow.md) first. Each prompt is a bounded stage with an evidence gate. Work in separate worktrees; update status only after the gate is met.

| ID | Work | Depends | Status |
|---|---|---|---|
| P15 | Evidence-grade audit (D-54) | P14 | technical work integrated; BCF app import and outside pilot **pending** (docs/p15/) |
| P16 | [Governed requirements](P16-governed-requirements.md) ([contract](../docs/p16/contract.md)) | P15 | done 2026-11-19 (gate evidence: [contract §6](../docs/p16/contract.md#6-gate-result-2026-11-19)); live copilot accuracy/cost **not measured** (no billed run) |
| P17 | [Controlled IFC edits](P17-controlled-edits.md) | P16 | done 2026-11-20 ([docs/p17/contract.md](../docs/p17/contract.md) §6) |
| P18 | [Coordination and team deployment](P18-coordination-deployment.md) | P17 | first slice done 2026-11-20 ([docs/p18/contract.md](../docs/p18/contract.md) §10); external-app BCF import and ru/kk review **pending** (owner) |
| P19 | [Analysis, concept BIM and digital twin](P19-engineering-concept-twin.md) | P18 | research |

P19 contains separate R6–R8 projects; split it into implementation plans after its scope and engineer validation cases are chosen.
