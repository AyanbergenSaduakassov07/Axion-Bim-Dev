# Axiom evolution execution queue

Read [orchestration](AGENT_ORCHESTRATION.md), [roadmap](../docs/roadmap.md), [architecture](../docs/architecture.md), and [two-agent workflow](../docs/agent-workflow.md) first. Each prompt is a bounded stage with an evidence gate. Work in separate worktrees; update status only after the gate is met.

| ID | Work | Depends | Status |
|---|---|---|---|
| P15 | Evidence-grade audit (D-54) | P14 | technical work integrated; BCF app import and outside pilot **pending** (docs/p15/) |
| P16 | [Governed requirements](P16-governed-requirements.md) ([contract](../docs/p16/contract.md)) | P15 | done 2026-11-19 (gate evidence: [contract §6](../docs/p16/contract.md#6-gate-result-2026-11-19)); live copilot accuracy/cost **not measured** (no billed run) |
| P17 | [Controlled IFC edits](P17-controlled-edits.md) | P16 | done 2026-11-20 ([docs/p17/contract.md](../docs/p17/contract.md) §6) |
| P18 | [Coordination and team deployment](P18-coordination-deployment.md) | P17 | done: first slice 2026-11-20 ([contract](../docs/p18/contract.md) §10), P18b clearance + auth-on e2e 2026-11-21 ([contract-b](../docs/p18/contract-b.md)); external-app BCF import and ru/kk review **pending** (owner) |
| P19 | [Analysis, concept BIM and digital twin](P19-engineering-concept-twin.md) | P18 | R7 first slice integrated ([docs/p19/r7-contract.md](../docs/p19/r7-contract.md)); R7 slice 2 (prompt to brief, [contract](../docs/p19/r7-slice2-contract.md)) integrated 2026-11-27, live eval waits on owner spend approval; R6 first slice (bounded beam check `ss-udl-v1`, "Not for design") integrated 2026-11-21; open: Revit acceptance, ru/kk review, engineer benchmark; R8 not started (needs an asset owner) |
| — | Real-model run: 23 enterprise IFCs, 5 defects fixed ([results](../benchmarks/RESULTS-enterprise.md), [assessment](../docs/assessment/2026-11-21-real-models.md)) | P19 | done 2026-11-21 (5a60240); trackpad navigation fixed |
| P20 | [Real-model hardening](P20-real-model-hardening.md): clash triage, gate calibration, beam inputs from IFC, federated viewer, georef offsets | real-model run | technical work done 2026-11-25 (C1-C5 merged, C6 747/753 with only the expected copilot 403s; [contract status](../docs/p20/contract.md#status)); open (owner): C2 Q1-Q3, C3 engineer tolerance review, Mac trackpad hand check; follow-ups: section-label merged 4b1ddfb; deferred item 3 merged dee61b7 (clash run error path, SQL groups, report-only badge note); badge excludes report-only criticals merged 2026-11-27; clash-dialog georef note merged 2026-11-27 |
| P21 | R5 team login ([contract](../docs/p21/contract.md)): password sign-in, invite links, members, personal API tokens, project audit log | auth-on team server | T1 backend merged 2026-11-25 (793dbeb); T2 web merged 2026-11-27 (99ebd18); open: manual team-server check (two browsers, real invite), backend enumeration via invite 409 accepted (invite holders only) |
| P22 | Identity matching and viewer measure ([contract](../docs/p22/contract.md)): re-exported element suggestions with confirm/reject, re-compare, point-to-point measure | local | done 2026-11-30: T1/T4/T5 Codex, T2/T3 Claude, lead-reviewed |
| **P23 🚨** | [Standards-first engine](P23-standards-engine.md): validated standards only, KZ packs, bSI rules, ISO 19650, international packs ([plan](../docs/standards/plan.md)) | P22 | **URGENT** — S0 started 2026-11-30; S1 blocked on СП РК texts |

P19 contains separate R6–R8 projects. The plan in docs/p19/plan.md lists each first slice and the owner decisions that block it.
