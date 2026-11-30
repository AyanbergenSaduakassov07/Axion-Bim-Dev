# P23 — Standards-first engine (URGENT)

Goal: every check that can block a delivery comes from a published standard (cited to the clause), the customer's
ИТЗ/EIR in IDS, or an owner-signed policy. Plan, architecture and inventory: [docs/standards/plan.md](../docs/standards/plan.md).
Expert findings to fold in: [docs/assessment/2026-11-30-expert-panel.md](../docs/assessment/2026-11-30-expert-panel.md).
Freeze `docs/p23/contract.md` per slice before branching; one worktree per task.

| Task | Deliverable | Gate |
|---|---|---|
| S0-a gate truth | `project_rule`/`heuristic` findings never block unless the stage policy opts in; MHI shown as advisory | Corpus rerun shows changed verdicts with reasons; no missing-input check passes |
| S0-b provenance surfaced | Source document, edition and clause on findings, HTML/BCF reports and certificate | Known-answer tests; certificate hash covers the source list |
| S0-c pack loading | Project picks packs from `standards/` (resolver: jurisdiction × object type × stage); pack id@version in audits | `tests/test_standard_packs.py` green; pack hash in certificate |
| S0-d landing vision labels | Build/MCP, DWG→IFC, Twin marked as roadmap on the landing | Owner review, deploy |
| S1-a KZ LOD/LOI packs | СП РК 1.02-114 Прил. Д/Е → IDS per stage П/РП/РД and object type, each spec with clause | Blocked on official text; clause per spec; reviewed by a Kazakh BIM specialist |
| S1-b Gosexpertiza profile | Submission checklist report: opens, ИТЗ, documentation match (manual attestation first), clashes | Gosexpertiza feedback recorded |
| S1-c ИТЗ builder | Form → IDS from the template, KK/RU/EN | Output passes IDS XSD and the pack test |
| S2 | buildingSMART validation-service rules, MVD profiles | Parity on bSI sample files |
| S3 | bSDD codes, ISO 19650 naming/status, COBie, BCF import/API | Round trip with Revit/ACC/BIMcollab |
| S4 | IFC+SG, UK, NL, NO, DE, US packs from public sources | Each verified against its source |
| S5 | On-prem, PostgreSQL, SSO, KZ hosting | Security review, load test |

Rule for every worker: never write a requirement without its source text in hand. Unknown → `pending_source`.
