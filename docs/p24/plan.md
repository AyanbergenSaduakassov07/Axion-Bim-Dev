# P24 — Full-model workspace: every IFC domain, calculation register, Autodesk-style shell (plan, 2026-12-02)

Owner request (2026-12-02):
- Read all the data in an IFC, including federated final projects: plumbing, electrical, soil/geotechnics, site and ground.
- Hold the structural and civil calculations (forces, members), or give a place to enter them.
- Rebuild the UI so Autodesk/AutoCAD users feel at home, with Notion-style project pages and a ChatGPT-style copilot, in the brand colours and fonts.

Owner decisions (2026-12-02):
- **Calculations: register + import.** Engineers enter or attach calculations (Lira-SAPR, SCIA, ETABS, Robot, Excel). Axiom reads the IFC structural analysis model, links each calculation to elements and clauses, and adds a frame solver as an engineering aid. No in-house design-code engine.
- **UI: new app shell, keep pages.** The existing routes move into a workspace layout. No page-by-page rewrite.

Standing rule (P23, owner 2026-11-30): nothing blocks a delivery unless it cites a published standard, the customer's ИТЗ/EIR, or an owner-signed policy. Calculations and solver output **never** gate a delivery. A clause reference on a calculation is what the engineer entered; Axiom never writes a requirement without its source text in hand (unknown → `pending_source`).

## What exists today (checked 2026-12-02)

| Area | State |
|---|---|
| Elements | `extract/extractor.py` reads every `IfcElement`. That covers MEP (`IfcFlowSegment`, `IfcDistributionElement`…) and IFC4X3 geotechnics (`IfcGeotechnicalElement`, `IfcBorehole`). No fixture or test proves the MEP or geotechnical path end to end. |
| Not read | The structural analysis domain (`IfcStructuralAnalysisModel`, `IfcStructuralMember`/`Connection`, `IfcStructuralLoadGroup`, `IfcStructuralResultGroup`: products, not elements). Systems and port connectivity (`IfcSystem`/`IfcDistributionSystem`, `IfcRelConnectsPorts`). Grids and annotations. Attributes and inverse relations beyond what the snapshot keeps. |
| Calculations | One closed-form beam aid (`beam_analysis.py`, `ss-udl-v1`, "Not for design"), with beam spans read from IFC (`extract/beam_span.py`). No register. |
| UI | React + Tailwind, tokens in `apps/web/src/index.css`. The brand there is Geist / Geist Mono, warm paper, an ink nav and the Axiom Labs orange accent; the shell keeps these tokens. Pages: Projects, Overview, Quality, Explorer, Quantities, Query, Revisions, Clash, Copilot. |

## Tracks

**D — full IFC read**
- D1 IFC inspector: any element's full attributes, every pset and qto, and its relations (spatial, aggregates, systems, ports, materials, types), read from the stored file on demand.
- D2 MEP systems and connectivity.
- D3 Geotechnical and site: boreholes, strata, geomodel, terrain.
- D4 Structural analysis model import: members, supports, loads, load cases and combinations, and results when present.

**C — calculations**
- C1 Calculation register: per project, linked to element GlobalIds. It records the method/software, the clause (engineer-entered, or `pending_source`), the status draft → checked → approved, attachments, and key results with units.
- C2 IFC analysis results shown per element: forces and utilisation where the file carries them.
- C3 Frame solver aid: 2D/3D frame from D4 or user input, labelled "Engineering aid, not a code check", with method version and assumptions on every result. Check the licence of the solver library before adding it.

**U — workspace shell**
- U1 App shell:
  - Top ribbon with tabs: Home, Model, Quality, Coordinate, Calculate, Docs.
  - Left: project/model tree. Right: properties (D1).
  - Bottom command line, plus a Ctrl+K palette with AutoCAD-style typed commands (`FIT`, `SECTION`, `MEASURE`, `CLASH`, `ISOLATE`, `HIDE`…).
- U2 Copilot dock: ChatGPT-style threads available on every page. It reuses `copilot/` and keeps citations.
- U3 Project pages: Notion-style block docs per project, with mentions of elements, findings, clashes and calculations.

## Waves

| Wave | Tasks | Why this order |
|---|---|---|
| 1 ([contract](contract-wave1.md)) | T1 = D1+D2+D3 inspector and domains · T2 = C1 register backend + API · T3 = U1 shell | Disjoint files. The shell gives D1 and C1 a home. |
| 2 | D4 + C2 analysis import · C1 web page · U2 copilot dock | Needs the T1 reader and the T3 shell. |
| 3 | C3 frame solver · U3 project pages | Needs D4 data. Engineer review before demo. |

## Gates
- Synthetic known-answer fixtures for each domain, built with the ifcopenshell API in `tests/fixtures`:
  - MEP: a duct system with 3 segments and 2 connected ports.
  - Geotechnics: a borehole with 2 strata.
  - Structural analysis: a 2-member frame with a point load and a result.
- Real check: the hospital and the Office ARC+STR+MEP set from `demo/real` open in the inspector with systems listed.
- The 37 e2e flows stay green through the shell move. New flows: Ctrl+K `FIT`, open the inspector, add a calculation.
- RU/KK for every new UI string.

## Risks
- Real exports rarely carry `IfcStructuralAnalysisModel`: Revit exports it only when asked, and Tekla doesn't. C1 must work without D4.
- Solver results will be read as design checks. Every surface carries the aid label, and an engineer qualifies the method before the demo.
- The shell move touches every page. Land it behind the existing routes, with no URL changes.
