# Axiom BIM roadmap — 2026-11-16

This roadmap applies to Axiom BIM only. Structra and the Axion shell are outside this delivery sequence. Axiom is currently a local IFC quality and revision tool. The target is a private, evidence-based BIM engineering workbench with controlled edits, bounded analyses, and an optional agent interface. See [target architecture](AXIOM_TARGET_ARCHITECTURE.md).

## Product rule

Every result identifies its model revision, rule or calculation version, inputs, evidence, applicability, and evaluation state. Missing inputs yield `insufficient_data` or `not_evaluated`, never a pass. MHI remains an information-quality measure. Structural adequacy requires a supported and validated analysis workflow with stated assumptions and qualified human review.

## Sequence and release gates

| Stage | User outcome | Delivery work | Exit gate |
|---|---|---|---|
| R0 — baseline and publication | Existing product stays usable; a safe portfolio release exists | Inventory branches, public history, licenses, secrets and deployment; define private development and public release flow | Reviewed snapshot contains no private data or credentials; branch roles documented |
| R1 — trusted audit | Every finding explains what was checked and why | Rule source/version/applicability; IFC conformance, IDS, project and geometry categories; outside pilot; BCF import check | Known-answer fixtures; no false pass for missing inputs; target BIM tool imports BCF |
| R2 — governed requirements | Projects select approved requirements | Validated, versioned YAML vocabulary and rule packs; typed read queries; local evidence | Invalid or unverified mappings refuse; pack versions reproduce results |
| R3 — controlled editing | Users correct model data manually or by prompt | Typed operations; properties and classifications first; preview, approval, new IFC revision, diff and undo | Original hash retained; unrelated elements unchanged; IFC round-trip and checks pass |
| R4 — spatial coordination | Users see actionable geometry conflicts | Evaluate clash library; tolerance and coordinate policy; federated-model support | Known clash and clearance fixtures; measured false positives and negatives |
| R5 — secure team deployment | Project teams work with controlled access | Auth, project permissions, backup/restore, quotas, resource limits, audit logs; database scaling from measured load | Unauthorized access rejected; restore drill; worker recovery verified |
| R6 — bounded engineering analysis | Engineer reviews one supported calculation | Choose jurisdiction, structural system, load cases, solver and analysis model; reference cases | Qualified engineer reviews benchmark and tolerances; missing inputs block conclusions |
| R7 — concept authoring | Prompts produce editable concept IFC | Structured brief, visible assumptions, constrained IFC primitives, validation and revision | IFC validity and project checks; clearly labeled concept status |
| R8 — digital twin | Model assets link to lifecycle data | Customer-backed inspection or sensor use case; asset identity, time and provenance model | Real owner, data rights and measurable user benefit |

Stages express dependencies, not dates. R1–R3 form the first product release path. R5 must precede any untrusted-network or team launch. R6–R8 are separately validated expansions; they do not imply that generated buildings are construction-ready.

## Current limitations and closure

| Limit | Closure |
|---|---|
| MHI is not structural safety or code compliance | Preserve its meaning; R6 adds explicit, bounded engineering checks |
| GlobalId-only revision matching | R1 measures ID stability; later add confidence-scored candidate matching with human confirmation |
| Limited geometry and no clash detection | R4 adds chosen checks with tolerances and coordinate validation |
| No model edits or BCF import | R3 creates revisioned edits; R1 verifies outbound BCF; inbound sync is a later scoped feature |
| Local single-user, SQLite single writer, process-local limits | R5 adds identity, backup, quotas and measured scaling |
| Copilot quality and privacy unproven | R2 typed tools, local-only default, consent controls and language evaluation |
| Limited independent user and model evidence | R1 and later gates require outside users, independent IFCs and documented failures |
| No operational twin | R8 only after a customer-backed asset-data use case |

## Repository and release policy

The existing Axion-Bim GitHub repository is public. The local development branch is ahead of public main. Prepare a reviewed portfolio snapshot as a separate public repository, then change the original development repository to private. Visibility changes cannot retract earlier clones or caches. The portfolio must use synthetic or licensed public fixtures, retain attribution and an honest scope statement, and contain no credentials or confidential model data. Selectively promote safe releases from private development. The semantic dashboard's co-author license is unresolved; reuse its design pattern, not its code.

## Execution prompts

Use [P14](../prompts/P14-baseline-publication.md) through [P19](../prompts/P19-engineering-concept-twin.md) in order of dependencies. Each has a bounded deliverable and gate. Revisit later stages after real user feedback.
