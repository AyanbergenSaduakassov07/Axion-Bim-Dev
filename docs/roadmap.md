# Axiom BIM roadmap — updated 2026-11-21

This roadmap applies to Axiom BIM only. Structra and the Axion shell are outside this delivery sequence. Axiom is currently a local IFC quality and revision tool. The target is a private, evidence-based BIM engineering workbench with controlled edits, bounded analyses, and an optional agent interface. See [target architecture](architecture.md).

## Product rule

Every result identifies its model revision, rule or calculation version, inputs, evidence, applicability, and evaluation state. Missing inputs yield `insufficient_data` or `not_evaluated`, never a pass. MHI remains an information-quality measure. Structural adequacy requires a supported and validated analysis workflow with stated assumptions and qualified human review.

## Sequence and release gates

| Stage | User outcome | Delivery work | Exit gate |
|---|---|---|---|
| R0 — private development copy | Existing public portfolio stays available; current code and plans move to a new private working repository | Inventory branches and tracked content; create private repo from current reviewed branch; document remotes and release flow | Private repo contains commit history, roadmap and prompts; original public repo remains public and unchanged |
| R1 — trusted audit | Every finding explains what was checked and why | Rule source/version/applicability; IFC conformance, IDS, project and geometry categories; outside pilot; BCF import check | Known-answer fixtures; no false pass for missing inputs; target BIM tool imports BCF |
| R2 — governed requirements | Projects select approved requirements | Validated, versioned YAML vocabulary and rule packs; typed read queries; local evidence | Invalid or unverified mappings refuse; pack versions reproduce results |
| R3 — controlled editing | Users correct model data manually or by prompt | Typed operations; properties and classifications first; preview, approval, new IFC revision, diff and undo | Original hash retained; unrelated elements unchanged; IFC round-trip and checks pass |
| R4 — spatial coordination | Users see actionable geometry conflicts | Evaluate clash library; tolerance and coordinate policy; federated-model support | Known clash and clearance fixtures; measured false positives and negatives |
| R5 — secure team deployment | Project teams work with controlled access | Auth, project permissions, backup/restore, quotas, resource limits, audit logs; database scaling from measured load | Unauthorized access rejected; restore drill; worker recovery verified |
| R6 — bounded engineering analysis | Engineer reviews one supported calculation | Choose jurisdiction, structural system, load cases, solver and analysis model; reference cases | Qualified engineer reviews benchmark and tolerances; missing inputs block conclusions |
| R7 — concept authoring | Prompts produce editable concept IFC | Structured brief, visible assumptions, constrained IFC primitives, validation and revision | IFC validity and project checks; clearly labeled concept status |
| P20 — real-model hardening | Clash list, gate and beam check usable on real vendor exports | Clash triage (pairs, ignore rules, grouping, status), gate calibration, beam inputs from IFC profile and material, federated viewer, georeference offsets ([assessment](assessment/2026-11-21-real-models.md)) | Schependomlaan clash under 2,000 groups; owner-approved gate policy; corpus rerun has 0 failed steps |
| R8 — digital twin | Model assets link to lifecycle data | Customer-backed inspection or sensor use case; asset identity, time and provenance model | Real owner, data rights and measurable user benefit |

Stages express dependencies, not dates. P20 comes from the [real-model run](../benchmarks/RESULTS-enterprise.md) (23 enterprise and landmark IFCs, 2026-11-21) and runs before further R6–R8 expansion. R1–R3 form the first product release path. R5 must precede any untrusted-network or team launch. R6–R8 are separately validated expansions; they do not imply that generated buildings are construction-ready.

## Current limitations and closure

| Limit | Closure |
|---|---|
| MHI is not structural safety or code compliance | Preserve its meaning; R6 adds explicit, bounded engineering checks |
| GlobalId-only revision matching | R1 measures ID stability; later add confidence-scored candidate matching with human confirmation |
| Clash runs are correct but noisy: 12,242 hits on Schependomlaan, 71% the design model against its own subcontractor models | P20 C1: model pairs, ignore rules, grouping, status workflow |
| The gate rejects every real vendor export (exporter schema where-rule findings block) | P20 C2: stage policy calibration, owner decides defaults |
| Beam check takes I and E from the user; no ULS or code combinations | P20 C3 derives section and material from IFC; R6 engineer gate for design checks |
| Viewer is single-model; no section or measure tools | P20 C4 federated view; Mac trackpad navigation fixed 2026-11-21 |
| Edits limited to properties and classification (P17); no BCF import | R3 widens edit operations on demand; R1 verifies outbound BCF; inbound sync is a later scoped feature |
| Token auth, backup, quotas on one SQLite server (P18, D-57) | R5 next: SSO/password login, shared database and queue when measured load needs them |
| Copilot quality and privacy unproven | R2 typed tools, local-only default, consent controls and language evaluation |
| Limited independent user and model evidence | R1 and later gates require outside users, independent IFCs and documented failures |
| No operational twin | R8 only after a customer-backed asset-data use case |

## Repository and release policy

The existing Axion-Bim GitHub repository stays public as the portfolio version. Create a separate **private** repository from the current reviewed development branch, including this roadmap and prompts. Use the private repository as the source of new development. Publish selected safe releases to the existing public repository only after review. The public repository already has history and cannot be made secret retroactively. The private copy needs no public model data beyond what is already in the source branch; never add customer IFCs, credentials or private evaluations to either Git history. The semantic dashboard's co-author license is unresolved; reuse its design pattern, not its code. See [Codex and Claude workflow](agent-workflow.md).

## Execution prompts

P14–P18 are done and P19 has its R6 and R7 first slices; [P20](../prompts/P20-real-model-hardening.md) (real-model hardening) is in progress — wave 1 merged (C1a clash triage backend, C2 gate calibration); Wave 2 in progress (F1 Codex backend follow-ups and C1b clash web in parallel, F1 first); C3/C5/C4/C6 queued. See [prompts/INDEX.md](../prompts/INDEX.md) and the [P20 contract](p20/contract.md) for status. Each has a bounded deliverable and gate. Revisit later stages after real user feedback.
