# Axiom BIM target architecture — 2026-11-16

## Scope

Axiom evolves independently of Structra and the Axion shell. The target is an IFC audit and editing workbench with bounded engineering analysis. It must identify its standards, inputs, assumptions, calculation versions and evidence. It does not make a general building-safety judgment or replace a licensed engineer.

## Existing foundation

Retain FastAPI → services → repositories, supervised subprocess jobs, immutable content-addressed IFC files, normalized extraction snapshots, deterministic rules, IDS, MHI, revision comparison, issue triage, React viewer and BCF export. The copilot is currently read-only. SQLite and local files suit local use; hosted team use needs R5.

## Modules and contracts

| Module | Owns | Contract |
|---|---|---|
| Model store | Source IFC, derived revisions, hashes, lineage | Revision ID, SHA-256, schema, provenance |
| IFC kernel | Parse, query and write through IfcOpenShell | Typed query or edit; no arbitrary agent code |
| Requirement packs | Versioned YAML mapping terms to IFC fields and requirement sources | Strict schema, verified status, pack hash |
| Audit engine | IFC conformance, IDS, project rules and bounded geometry | Rule/version, required inputs, evidence, status, coverage |
| Operation service | Preview, validate, approve, apply, undo | Typed operation, preconditions, diff, approver, new revision |
| Analysis adapters | Specific engineering calculations | Separate analysis model, units, loads, supports, assumptions, solver version |
| Assistant gateway | Language interpretation and explanation; optional MCP | Allowlisted typed tools, read-only default |
| Workbench | 3D inspection, findings, editing and comparison | API/OpenAPI; server is source of truth |

IFC and revision lineage remain the model record. Render meshes are caches. An analysis model and operational observations are separate artifacts linked to a revision and asset identity.

## Request and change flow

1. Upload retains source bytes and enqueues extraction.
2. Validation records applicability, missing inputs and evidence.
3. Natural language maps to a declared requirement or typed query; services execute locally.
4. An edit proposal records target GlobalIds, precondition revision/hash, parameters and rollback.
5. The server previews and validates it; authorized approval applies it to a copy.
6. Axiom writes a new revision, reruns affected checks and records before/after evidence.
7. Analysis adapters consume a separately declared model and never silently alter IFC.

## Confidentiality and cost

Model bytes, geometry, rules and solvers stay local by default. External model context requires an organization setting and per-request user consent; send only selected evidence, never the full IFC by default. YAML packs must contain no sensitive values if they may enter provider context. Support a local model, bounded provider context, redaction, audit trail and token budget. Cache deterministic results by model hash, pack hash and solver version.

## Integration choices to verify

- Benchmark buildingSMART IFC validation locally; integrate a bounded validator rather than its whole web application.
- Use IfcOpenShell authoring APIs for limited edits. Evaluate Bonsai as a separate manual authoring companion; its GPL license differs from the library's LGPL license.
- Choose a geometry/clash engine using known fixtures, false-positive rate, coordinate correctness and memory measurements.
- Pick one jurisdiction and structural case with an engineer before choosing a solver.
- Keep SQLite until measured team/concurrency requirements justify a shared database and distributed jobs.
- Keep the semantic dashboard as an architectural reference until its co-author license is resolved.

## Repository policy

Axiom remains one codebase with two GitHub repositories: the existing public Axion-Bim portfolio and a new private development copy of the current branch. The private repo owns new work and this roadmap. Reviewed releases can be promoted to the existing public repo. Preserve Git history, attribution and MIT license; remember that prior public history remains public. Third-party projects enter as pinned libraries or adapters after license, compatibility and fixture checks. Codex and Claude use separate worktrees and integrate one branch at a time.

## Acceptance evidence

Each stage needs known-answer IFCs, negative and missing-data cases, measured runtime/memory, outside user review and honest scope. Structural releases additionally need reference calculations, tolerances and qualified engineer review.

## Product decisions (2026-11-16)

| ID | Decision | Alternatives | Why / risk |
|---|---|---|---|
| A-1 | Keep three repos; unify via IFC + provenance contract | Monorepo merge | Merge costs weeks, ifcopenshell pin conflict, no user value. Risk: contract drift → bridge test in CI |
| A-2 | Axiom's rule engine is the oracle for reconstruction and for agent edits | LLM self-verification | Deterministic, versioned, already tested. Risk: rules cover metadata/geometry sanity, not design intent |
| A-3 | LLM emits typed operations, never code or file edits | Code-exec sandbox | Reversible, auditable, validator-gated |
| A-4 | VLM only for labels/triage, never geometry | VLM-first reconstruction | Precision mandate; deterministic wins on vector; VLM hallucination is unfalsifiable on geometry |
| A-5 | No new scene-graph; IFC + revision id is the shared model | Custom unified graph | YAGNI; IFC already carries relations. Revisit when constraints are stored |
| A-6 | Missing info stays visible: unconfirmed materials, unclassified, assumed heights | Fill defaults | Never fabricate. Slab fix uses the existing "unconfirmed" convention |
| A-7 | Simulation is a separate artefact with explicit assumptions, labelled preliminary | Embed results in IFC | Keeps pillar III decoupled; distinguishes visualisation / analysis / twin |
| A-8 | Defer OpenSees, Open CASCADE direct use, CadQuery, NetworkX | Adopt now | ifcopenshell already wraps OCC (kernel check uses it); no current need. Overkill today |
| A-9 | Defer digital twin entirely | Prototype | No sensor customer; risk of demo-ware |

## Competitive reasoning
- Likely commoditised by general models: chat Q&A over IFC, summarising reports, simple property edits.
- Durable: measured precision on real local drawings, deterministic rule+IDS+provenance chain, BCF/Revit round-trip, Kazakhstan-specific norms/localisation, local-data posture, revision-level audit trail.
- "Everything agentic" is not a moat; *verified* agentic edits (validator-gated, reversible) are.
