# AXION engineering decisions (2026-11-16)

Product-level decisions from the audit. Axiom-internal decisions D-01…D-50 stay in `DECISIONS.md` (D-51 added there).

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
