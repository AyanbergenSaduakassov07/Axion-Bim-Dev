# AXION project audit — 2026-11-16

Evidence-based. Every claim below was observed in this session (commands in AXION_IMPLEMENTATION_LOG.md) or is cited to a file. Not covered: Structra-cad2bim-archive (6 commits, public Pages demo, superseded), Structra-evalsets (data).

## 1. What exists — four directories, three products

| Dir | What it is | Stage | Evidence |
|---|---|---|---|
| `Projects/Structra` | **Pillar I engine**: drawings → reconstructed IFC. Python engine (`engine/structra`: ingestion, vision, geometry, reconstruction, bim, validation, analysis), FastAPI (`apps/api`), web review UI. 224 commits | Most mature on its niche (residential vector PDF, set A) | 569 tests pass (58 s); `docs/roadmap/PROGRESS.md`: 26 done / 9 partial / 13 planned of 48 CPs |
| `Projects/axiom-bim` | **Pillar II checker**: IFC → extract → IDS + Python rules → MHI score → revision compare → 3D viewer (ThatOpen) → grounded copilot → BCF 2.1. 62 commits | Working product, D-01…D-50 | 271 pass, 1 xfail; ruff clean |
| `Projects/axion` | **Brand/UX shell**: Next.js/Vite app, design system, mock agent over SSE, prompt queue. 24 commits | Design + front-end scaffold; no engine behind it | `design/DECISIONS.md`; "Copilot UI over SSE with the mock agent" |
| `Projects/Structra-cad2bim-archive` | First-generation CAD2BIM demo | Archived | 6 commits |

**Relationship**: not duplicates; stages of one pipeline that were never wired together. Structra = *read & reconstruct*, Axiom = *check & coordinate*, Axion = *the name and UX over both*. Before this session there was no code link: grep of `axiom-bim/src` for Structra returned nothing, and Structra pins `ifcopenshell>=0.8.4,<0.9` while Axiom pins `0.9.0.post1`, so they cannot share one virtualenv.

## 2. Verified behaviour

- Structra → Axiom bridge **works**: `structra synth` → `structra run` → `axiom audit model.ifc` ingests and audits cleanly (no `error` status, GEO-001/002/003, SPA-001/002, MET-001 all pass on 60 elements).
- The bridge exposed a **real defect** (fixed, see log): Structra wrote `IfcSlab` with no material and no `Qto_SlabBaseQuantities`. Axiom flagged MAT-001 ×3 (high) and QTO-001 ×3 (medium). After fix: MAT-001 3/3 pass, QTO-001 27/27 pass.
- Remaining audit output on Structra IFC: CLS-001 warning ×60 (no classification reference). Correct and expected: drawings carry no classification; inventing one would be fabrication.

## 3. Maturity by capability

| Capability | Status | Where |
|---|---|---|
| Vector PDF → walls/openings/rooms | **Production-grade for set A only** (5/5 outlines ≤10 mm; 209 openings hosted; 75/105 room areas ≤15%) | `Structra/engine/structra/ingestion/*`, `docs/audits/AUDIT_2026-11-01.md` |
| DXF | Implemented | `ingestion/` , `tests/fixtures/dxf.py` |
| DWG | Implemented via ACadSharp sidecar (test fixture builds DWG from DXF) | `ingestion/dwg.py` |
| Scanned PDF / raster | **Experimental**: OCR measured (CP22), `vision/raster_walls.py` 6.6 KB, `detector.py` 1.3 KB; no precision claim | `vision/` |
| IFC export | Parametric extrusions, real voids/fills, kernel volume cross-check (max rel dev 3.3e-14) | `bim/ifc.py` |
| Gravity takedown | Implemented, labelled preliminary; 3.1% load unresolved on set A, one beam check failing | `analysis/gravity.py` |
| FEM / OpenSees / PyNite | **Missing** (PyNite is a roadmap item) | roadmap |
| IFC validate + score + compare | **Production-quality** | `axiom-bim/src/axiom/{rules,score,services}` |
| 3D viewer, BCF, Revit hand-off | Working | `apps/web/src/viewer`, `report/to_bcf` (D-50) |
| NL copilot | Read-only Q&A over audit data with citation grading; **no write tools** | `axiom/copilot` |
| NL editing, undo, versioned edits | **Missing** (revision *comparison* exists; edit history does not) | — |
| Auth / tenancy / backup | **Missing** in both Structra (go/no-go: hosted pilot NO-GO) and Axiom | `PILOT_GO_NO_GO_2026-11-05.md` |
| Digital twin / sensors | **Missing**; correctly deferred | — |

## 4. Technical debt and risks (ranked)

1. **Licence blocker (Structra)**: inherited PolyForm Noncommercial material, no chosen commercial path. Paid pilot = NO-GO by the repo's own report. Owner/legal decision; not touched.
2. **Two engines, two ifcopenshell versions, two data models.** No shared element identity. Structra's provenance lives in `Pset_StructraProvenance`; Axiom's finding identity lives in its own DB.
3. **Generalisation**: precision work is overwhelmingly one drawing set ("set A", passes 1–21). Independent sets are the acknowledged open gate.
4. **Security**: both are localhost-trust designs. Structra's H/M findings from 2026-11-04 are reported fixed; not re-audited here.
5. **Flaky test, unreproduced**: `axiom-bim/tests/test_migrations.py` failed once in a `-x` full run (concurrent with another process), passed alone and in two further full runs. Cause unknown; do not call it fixed.
6. **Axion shell has uncommitted work** (`git status`: design/DECISIONS.md, BRAND.md, B4.md, logo/final, marketing-video). Not touched.
7. Structra has stale branches (`agent/progress`, `agent/r1-r2`, `fix/b2-time-budget`, `wip/task7-minor-losses`) — merge or delete; owner call.

## 5. Not production-ready

Everything reading scanned/raster input; any simulation; any write path from an LLM; hosted use.
