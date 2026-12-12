# P25 — Pilot hardening (from the 2026-12-12 BIM pilot audit)

Source: the pilot audit of main `45df449` (private doc, link in `.claude/handoff.md`), plus owner feedback on 2026-12-12: the app lags and freezes when switching tabs on big models, Revit and Archicad must work straight from export, and every applicable standard and law must be covered before a real pilot.

**Goal:** a Kazakh design-institute engineer can run a full review on their own, on real 50–300 MB models, without asking us anything, and every finding they see is one they would accept.

P25 runs inside P23 (standards-first). It does not replace S1–S5. It fixes what the audit showed blocks a real pilot, and it feeds G-40 (independent users) directly.

## Exit gate (all must hold before the external pilot)

1. On every real KZ model in the corpus, the clash dialog shows both elements highlighted and framed. The e2e test checks this on the 73 MB hospital model.
2. One verdict everywhere. Revision list, MHI card, gate page, report and certificate show the same pass / fail / undecided decision. A test compares them.
3. An engineer who has never seen the app goes from "new project" to a verdict and an exported BCF in ≤ 10 minutes, with no help. Recorded with one real engineer.
4. The default findings view shows design findings first, grouped by rule. Exporter-settings findings are collapsed into one section. The ARC model opens with ≤ 50 rule groups.
5. Performance budgets, measured in the Playwright perf spec on the hospital model:
   - switching between workspace tabs takes < 300 ms with no reload of the model;
   - no main-thread task over 200 ms after the first load;
   - the findings page renders in < 1 s for 40,000 findings.
6. Every KZ rule shown in the UI names its document, edition and clause. A rule that has not been checked by a specialist is labelled "draft — not verified".
7. A Revit export and an Archicad export made with our published presets pass the check with zero exporter-settings blocking findings. A BCF file round-trips into both tools and opens on the right element.

## Workstreams (ranked)

| # | Workstream | Why first | Waves | Owner |
|---|---|---|---|---|
| A | Pilot blockers: clash highlight, findings triage, one gate source, upload with verdict | The audit's four blockers; nothing else matters if these fail in front of an engineer | W44 | Codex T1–T4, lead reviews and runs Playwright |
| E | Performance: tab switch, large models, findings rendering | Owner-reported freezes; a laggy demo loses the pilot | W44 (diagnosis), W45 | Lead diagnoses, Codex implements |
| D | Engineering UX: names, storeys and grid axes instead of GlobalIds; KZ stage vocabulary (ЭП / П / РП / исполнительная); viewer defaults (fit on load, discipline colours, storey plan, section units); grouped BCF; duplicate elements across disciplines; i18n leftovers; sample project onboarding; room-programme table editor; hide env vars in the assistant | Engineers judge the tool by these in the first minute | W45–W46 | Codex |
| C | Revit / Archicad native exchange | "Export and drop it in" must work first time | W46 | Codex + lead verifies in the real tools (owner machine) |
| B | Standards and law credibility | Nobody may question the quality at the pilot | W47 + continuous | Lead + owner actions |
| F | Platform: PostgreSQL, 200 MB+ load test, KZ hosting | Needed for a ministry, not for the first institute pilot | after the pilot starts (S5) | Lead, blocked on G-52 owner decision |

## Wave plan

| Wave | Tasks | Gate |
|---|---|---|
| **W44** (started 2026-12-12) | T1 clash 3D focus + ghosting; T2 single gate decision source, empty-set IFC-SCHEMA never blocks; T3 upload card with verdict; T4 findings grouped by rule, exporter findings collapsed; lead: tab-switch diagnosis | CI green, full Playwright green, exit gate items 1, 2 and 4 hold on the hospital model |
| W45 | Performance fixes from the W44 diagnosis: viewer kept alive across tabs (no remount, no re-parse), fragments in memory per revision, IFC parsing off the main thread, virtualised long tables; perf spec with budgets in CI | Exit gate 5 |
| W46 | Engineering UX list (workstream D); Revit and Archicad presets + docs; BCF round trip on real tools | Exit gates 3 and 7 |
| W47 | Provenance pass: every KZ-FIRE, kz_mgn and pack rule carries document, edition, clause and reviewer status, shown in UI, report and certificate; draft packs labelled. Gosexpertiza pre-check card, ИТЗ builder, schedule check in the upload flow (§B) | Exit gate 6 |
| W48 | Documentation reading (§G): G1 drawing reader, G2 drawing ↔ model, G7 ИТЗ builder, G8 Gosexpertiza card | G2 findings on a real drawing set |
| W49 | G3 explanatory note and ТЭП, G4 DXF/DWG | ТЭП check on a real ПЗ |
| W50 | G5 OCR of scanned sheets, G6 СПДС drawing rules from published texts | Exit gate 8 |
| Pilot | One institute, wave-1 projects, signed feedback (G-40); fixes go into W51+ | Signed feedback recorded |

## C. Revit and Archicad: chosen route

**Recommendation: IFC + BCF with published, tested export presets.** A native add-in comes later, only when a pilot asks for it.

| Route | Verdict | Reason |
|---|---|---|
| IFC export with Axiom presets, plus a BCF 2.1/3.0 round trip | **Do now** | Works with every authoring tool and is what Gosexpertiza receives anyway (СП РК 1.02-117). It needs no licence, and the data stays in KZ. |
| A "Send to Axiom" Revit add-in and Archicad add-on that upload the export and pull BCF | Later (after the pilot asks) | Saves the export → upload step. Needs the Revit API in C# and the Archicad API, signing, and one build per release year. |
| Upload a .rvt and convert it with Autodesk APS Model Derivative | No | Paid cloud outside Kazakhstan, which conflicts with data localisation and S5. RVT only. |
| Read .rvt / .pln directly | No | Closed formats with no open parser. |

W46 deliverables:

- A Revit IFC export configuration file (IFC4 Reference View; "Store IFC GUID" on; base quantities on; space boundaries 1st level; KZ property-set mapping).
- An Archicad translator (IFC4 Reference View; zones exported as IfcSpace).
- Both linked from the upload card, with a one-page guide in Russian and Kazakh.
- A known-answer test that the preset exports of the sample models pass with zero exporter-settings blocking findings.
- A BCF round trip checked by hand in Revit (BCF Manager) and Archicad (Issue Organizer), recorded in `docs/revit.md` and a new `docs/archicad.md`.

## E. Performance: diagnosis so far

Each workspace tab is its own route, so switching tabs unmounts the page and its `Viewport`. Coming back runs `createViewer` again and loads and converts the IFC again (`viewer/cache.ts` only shortens the download). On the 73 MB hospital model this is seconds of main-thread work: this is the freeze the owner sees.

W45 fixes it in this order:

1. Keep one viewer alive in the workspace shell and re-attach its canvas, instead of creating a viewer per page.
2. Keep the converted fragments in memory per revision for the session.
3. Move IFC → fragments conversion into the existing `convert.worker.ts`.
4. Virtualise the findings and clash tables.

Each step is measured before and after with the Playwright perf spec.

**Status 2026-12-12:** steps 1–3 are done (keep-alive workspace pages, IndexedDB fragment cache, `convert.worker.ts`). The remaining freeze was continuous redraw: the renderer drew the whole model every frame even when idle. The viewer now renders on demand (`viewer/demand.ts`: frames only for 500 ms after a camera, input, resize or fragments change). `e2e/perf.spec.ts` on the hospital model with a GPU-backed Chromium: tab switch about 31 ms, no long task (was 869 ms, with back-to-back tasks of 290–370 ms). Step 4 is dropped: the findings and clash tables are already paged by the server.

**Status 2026-12-12 (later):** W44-T3 merged: the upload card shows the gate verdict and blocking count with "Open findings" / "Open in 3D", and the project overview offers it for an empty model. W46-T1 merged: findings, clash and comparison rows show element name and storey, with the GlobalId as a secondary copyable line (grid axes still open: not stored per element). Owners can delete a project (`DELETE /projects/{id}`, members page), which also removes stored files no other project uses. Open: the hard clash run on the 7-model Sixty5 tower (840 MB) hits the 900 s job limit after 1 of 7 model pairs, so clash speed on real projects is the next performance item.

**Open 2026-12-12 (owner testing):** the owner still sees freezes and FPS drops across the app, not only on tab switch. Next performance item, before clash speed: a whole-app pass. Profile each workspace page (Overview, Explorer/3D, Quality, Clash, Comparison, Members) with the Chromium performance panel on the real demo DB. Record long tasks, re-renders and frame rate during orbit, selection and scrolling. Fix the top causes, then add budgets to `e2e/perf.spec.ts` for each page.

## B. Standards and law coverage

The rule is unchanged (owner decision 2026-11-30): a requirement is implemented only from its published source text. An item with no source text stays `pending_source`. The inventory lives in [standards plan §5](../standards/plan.md) and the gap register in [credibility plan](../standards/credibility-plan.md). P25 adds the legal layer and the pilot-facing proof.

| Area | Document | Status | P25 action |
|---|---|---|---|
| Construction law | Закон РК «Об архитектурной, градостроительной и строительной деятельности в РК» (verify current edition) | not cited | Cite it as the basis for expertise and BIM obligations in the report header. Text check only, no rules. |
| BIM obligation | Order 114 and СП РК 1.02-114 / 1.02-117 | 1.02-117 mapped, 33 of 50 checked | Close the 6 "possible" items. Get a specialist sign-off (G-10) and the Gosexpertiza checklist (G-11). |
| ИТЗ / EIR | Customer ИТЗ, СП РК 1.02-114 Прил. Д/Е | draft packs | Packs stay `draft` until G-10. **W47: ИТЗ builder** (pick stage, object type and sections from Прил. Д/Е → project IDS, editable, saved per project), so check 2 below runs against the project's own ИТЗ, not only the generic pack. |
| Gosexpertiza pre-check | [Gosexpertiza 2026-08-20](https://www.gosexpertiza.kz/node/316190): (1) IFC opens, (2) model matches ИТЗ, (3) model matches documentation, (4) no clashes | 1, 4 done; 2 partly; 3 partly (G-12) | **W47:** a "Gosexpertiza pre-check" card on the gate page with those four lines, each linked to its evidence; a line with no evidence shows "not checked", never pass. |
| Model vs documentation | СП РК 1.02-117 п. 7.2.3, 8.1 (4) | G-12 partly: room, door/window and quantity schedules (CSV, XLSX, vector PDF tables) | **W47+:** run the schedule check from the upload flow; then drawing sheets: room numbers, marks and axes read from vector PDF plans against the model. Open after that: DWG (via PDF), OCR of scanned sheets, explanatory note (ПЗ) key figures (areas, storeys, capacity). |
| Fire and access | СП РК 2.02-101-2022, СП РК 3.06-101-2012 | KZ-FIRE-001..016 and kz_mgn, advisory | Clause, edition and reviewer for each rule (W47). Advisory until reviewed. |
| Electronic signature | Закон РК «Об электронном документе и электронной цифровой подписи» | none | ЭЦП through NCALayer (G-50). |
| Personal data | Закон РК «О персональных данных и их защите» (data localisation; verify articles) | not assessed | A data-residency statement for the pilot. KZ hosting (G-52). |
| International | ISO 16739, IDS 1.0, BCF, ISO 19650, bSI validation rules | strong | Keep parity green. Cross-check with validate.buildingsmart.org and one commercial checker (G-43). |

Every "verify" item is checked against the primary text before it is cited anywhere a customer can see.

## G. Project documentation: read drawings fully, check them against the model, the ИТЗ and the norms

Owner decision 2026-12-13: Axiom must read the whole drawing set and the explanatory note, not only schedules, and check them against the model, the project ИТЗ and every norm we hold the text of. This closes Gosexpertiza check 3 (model matches documentation, СП РК 1.02-117 п. 7.2.3, 8.1 (4)) and G-12.

| # | Task | Input | Output | Wave |
|---|---|---|---|---|
| G1 | Drawing reader | Vector PDF sheets (Revit, Archicad, AutoCAD exports) | Per sheet: title block (шифр, стадия, лист, наименование, масштаб), sheet kind (plan, section, elevation, schedule, cover, other) and storey, every text item with position, recognised tokens: room tags (number, name, area), door/window marks, grid axis bubbles, level marks (±0.000, +3.300), dimension strings | W48 |
| G2 | Drawing ↔ model cross-check | G1 sheets + latest revisions | Rooms per storey (number, name, area), marks per storey, grid axis names and spacing vs IfcGrid, level marks vs IfcBuildingStorey elevations, sheet list vs model sections. Findings carry sheet + position and the element, open in the viewer | W48 |
| G3 | Explanatory note (ПЗ) and ТЭП | PDF or DOCX text | ТЭП table (площадь застройки, общая площадь, строительный объём, этажность, вместимость) vs values computed from the model | W49 |
| G4 | DXF / DWG | DXF via ezdxf (layers, blocks, attributes); DWG through a converter chosen by licence (ODA File Converter vs LibreDWG, owner decision) | Same sheet model as G1, exact instead of heuristic | W49 |
| G5 | Scanned sheets | Raster PDF/PNG, rasterised with pypdfium2, OCR with Tesseract (rus + kaz) | Same sheet model, each token marked "OCR, confidence n" | W50 |
| G6 | Drawing rules (СПДС) | Title-block and sheet composition rules from published texts: ГОСТ 21.101 (main requirements), ГОСТ 21.501 (architectural and structural drawings), composition per stage from the KZ norm on project documentation; ИТЗ sheet list | Advisory findings on the drawing set. Each rule cites document, edition, clause. `pending_source` until we hold the text | W50 |
| G7 | ИТЗ builder | Прил. Д/Е of СП РК 1.02-114 (official text in `data/sprk/`) | Per project: stage, object type, required sections, required sheets and model content → a saved, editable project ИТЗ that generates IDS and the G6 sheet list | W48 |
| G8 | Gosexpertiza pre-check card | Their four published checks | Gate page card, each line linked to evidence (schema gate, ИТЗ/IDS, G2/G3, clash); missing evidence = "not checked" | W48 |

Exit gate 8 (added): on one real project with a full drawing set (PDF) and its models, Axiom reads every sheet, lists every room, mark, axis and level mismatch with sheet and element, and an engineer confirms ≥ 90 % of the mismatches are real.

Real corpus: we need public drawing sets that match public IFC models (owner action 6). Synthetic sheets made with reportlab cover the unit tests only.

## Owner actions (blocking the exit gate)

1. A Kazakh BIM specialist reviews the Прил. Е → IFC mapping and the KZ-FIRE / kz_mgn clause table (G-10).
2. A Gosexpertiza meeting: get their model checklist (G-11).
3. One design institute and two of their wave-1 models under NDA (G-40, G-42).
4. Run the Revit and Archicad preset exports and the BCF round trip on a machine with both tools (W46). The lead prepares the scripts.
5. Ask KazNIISA about licence terms for KZ-TIMSO, so IEC 81346 and KZ-EXT checks can be added.
6. One real drawing set (PDF, ideally also DWG) with its IFC models: from the pilot institute under NDA, or a public set we find (G1/G2 exit gate 8).
7. Choose the DWG route by licence: ODA File Converter (free, proprietary licence terms) or LibreDWG (GPL) (G4).
8. Get the texts of ГОСТ 21.101 and ГОСТ 21.501 as adopted in KZ, and the KZ norm on the composition of project documentation (G6).
