# Axiom evolution execution queue

Read [roadmap](../docs/AXION_ROADMAP.md), [architecture](../docs/AXIOM_TARGET_ARCHITECTURE.md), and [two-agent workflow](../docs/CODEX_CLAUDE_WORKFLOW.md) first. Each prompt is a bounded stage with an evidence gate. Work in separate worktrees; update status only after the gate is met.

| ID | Work | Depends | Status |
|---|---|---|---|
| P14 | [Create private development copy](P14-baseline-publication.md) | current product | done (private repo verified; release process documented) |
| P15 | [Evidence-grade audit](P15-evidence-audit.md) | P14 | doing (Task 1 provenance; see docs/P15_IMPLEMENTATION_LOG.md) |
| P16 | [Governed requirements](P16-governed-requirements.md) | P15 | todo |
| P17 | [Controlled IFC edits](P17-controlled-edits.md) | P16 | todo |
| P18 | [Coordination and team deployment](P18-coordination-deployment.md) | P17 | todo |
| P19 | [Analysis, concept BIM and digital twin](P19-engineering-concept-twin.md) | P18 | research |

P19 contains separate R6–R8 projects; split it into implementation plans after its scope and engineer validation cases are chosen.
