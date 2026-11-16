# AXION architecture

## 1. Current

```
 drawings (PDF/DXF/DWG)           IFC (any authoring tool)
        │                                  │
   Structra engine ──── model.ifc ───►  Axiom BIM
   ingest→views→walls/openings          extract → IDS+rules → MHI
   →BuildingModel→IFC(+kernel check)    → compare → viewer → copilot → BCF
        │                                  │
   Structra API/web (review)           Axiom API/web  (+ Axion brand shell, mock agent)
```
Two Python codebases, file-based hand-off (IFC), no shared identity, no shared library version.

## 2. Answers to the ten questions

1. **CAD parsing sound?** Yes for vector input: deterministic parsing (ezdxf, PyMuPDF paths, Shapely) with a measured benchmark. Raster path is thin and unproven.
2. **Vector preserved?** Yes: `ingestion/vector_walls.py`, `vector_openings.py`, `pdf.py` read vector paths; rasterisation is confined to `vision/`.
3. **VLM where deterministic is better?** No evidence of that; `lmm` is an optional extra, off by default. Keep it that way: VLM only for labels/room names/low-confidence triage, never for geometry.
4. **Mesh vs BIM?** Semantic parametric: `IfcExtrudedAreaSolid` + `IfcOpeningElement` voids + types + psets. Good. Not yet constraint-bearing.
5. **IFC vs GLB?** IFC is the truth; GLB/ThatOpen fragments are a render cache (`viewer/getCached/putCached`). Correct.
6. **Unified representation needed?** Yes, but small: a stable element identity + provenance contract, not a new scene graph (see §3).
7. **Constraints/relationships/provenance?** Relationships: voids/fills/containment yes. Provenance: Structra per-element confidence + source detections; Axiom per-finding evidence. Constraints (parallelism, grid alignment): not stored.
8. **Safe agent tool execution?** Read side: yes (copilot is grounded, graded, cannot compute). Write side: no tools exist; good default.
9. **Simulation without rebuilding data model?** Yes if analysis consumes the IFC + a separate analysis-model artefact with explicit assumptions (Structra's `analysis/` already separates them).
10. **Stack appropriate?** Yes for ≤ tens of users: SQLite, subprocess job runner, FastAPI. Not for hosted multi-tenant.

## 3. Target: modular monolith, one repo boundary at the IFC file

Do **not** merge the repos now. Merge the *contract*.

| Subsystem | Owner today | Rule |
|---|---|---|
| Ingest + reconstruct (Pillar I) | Structra | Emits IFC + `Pset_StructraProvenance` + a sidecar `reconstruction.json` (source sheet, bbox, confidence, assumed-vs-measured) |
| Model kernel / edit ops (Pillar II write) | new, inside Axiom `services/` | Typed, validated, reversible operations only (below) |
| Check (rules, IDS, MHI) | Axiom | Unchanged; the oracle for every edit |
| Revision/provenance store | Axiom repo layer | Edits create a new revision; compare already exists |
| Agent layer | Axiom copilot | Plans → proposes ops → validator → human approval → apply |
| Analysis (Pillar III) | Structra `analysis/` first | Own artefact; never mutates IFC; results labelled preliminary |
| UI | Axion shell over both | One brand, two apps until the API contract stabilises |

### Edit-operation contract (prerequisite for agentic editing)
`Operation{id, kind, target GlobalId, params, precondition, inverse}`. The LLM emits Operation JSON only. Server applies via ifcopenshell API into a **new revision**, runs the rule set, returns a diff (existing `compare`) and waits for approval. Undo = revert to parent revision. No code execution by the model.

### Why this holds up
- Free rollback/versioning: revisions already exist.
- Safety: the validator is the existing rule engine, not the LLM.
- Pillars stay decoupled: IFC file and revision id are the only shared nouns.

## 4. Migration
1. Contract first (done in part): bridge test + slab fix.
2. Pin alignment: move Structra to `ifcopenshell==0.9.x` behind its test suite (569 tests + kernel check as safety net). Owner approval; touches a dependency pin.
3. Add `reconstruction.json` sidecar; Axiom surfaces it in the viewer ("measured vs assumed").
4. Edit ops v1 (3 kinds: set property, set quantity, resize extrusion depth).
5. Only then agent write tools.
