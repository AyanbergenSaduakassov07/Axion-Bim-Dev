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
| W48 | Full IFC review (§G): G1 model passport, G2 declared vs measured ТЭП, G3 ИТЗ builder, G4 Gosexpertiza card, G5 norm coverage register | Passport and ТЭП on the real corpus |
| W49 | G6 norm checks (first wave-1 clauses), G7 expert conclusion | Expert conclusion on a real model set |
| W50 | G6 remaining checkable clauses | Exit gate 8 |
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

## G. Full IFC review: read everything the model says and assess it like an expert

Owner decision 2026-12-13: Axiom must read the IFC completely, including the documentation the model carries about itself, compare it with the project ИТЗ and every norm we hold the text of, and give the assessment a professional expert would give. 2D drawing reading (PDF/DWG sheets, OCR) is deferred until after the pilot (see "Later" below).

What we read today: elements, properties, quantities, materials, geometry (clash, quantities), spaces and boundaries, grids, storeys, classification references (rules), IDS/packs, bSI rules, KZ-FIRE, kz_mgn. What we do not read or check yet:

| # | Task | What it reads | What it checks / outputs | Wave |
|---|---|---|---|---|
| G1 | Model passport | IfcProject, IfcSite (address, georef, land title), IfcBuilding (Pset_BuildingCommon: storeys, planned areas, occupancy), units, authoring tool and author org (IfcOwnerHistory/IfcApplication), IfcDocumentReference/IfcDocumentInformation and IfcApproval links, classification systems used, IfcZone/IfcSystem inventory | A passport page and report section: what the model declares about itself, with missing items flagged against the ИТЗ and 1.02-117 | W48 |
| G2 | Declared vs measured (ТЭП) | Building and storey geometry, spaces | ТЭП computed from the model (площадь застройки, общая/полезная/расчётная площадь, строительный объём, этажность, высота) by the KZ calculation rules, compared with the values the model declares (Pset_BuildingCommon, Qto_BuildingBaseQuantities, space quantities, storey elevations). Area rules held (2026-12-13, ЕГФНТД): residential СП РК 3.02-101-2012* Прил. А (А.1–А.8, обязательное), public СП РК 3.02-107-2014* Прил. Б (Б.1–Б.10, обязательное). Step 1 (Codex) measures with Axiom's geometric method; step 2 (G2b) applies these clauses: per-room net area between finished surfaces, Б.2/Б.3 room-type exclusions, balcony/loggia coefficients (А.8), storeys counting (А.5/Б.8) | W48 |
| G3 | ИТЗ builder | СП РК 1.02-114 Прил. Д/Е | Saved project ИТЗ → IDS; the review runs against the project's own ИТЗ (Codex task running) | W48 |
| G4 | Gosexpertiza pre-check card | Their four published checks | Gate page card, each line linked to its evidence; check 3 (model ↔ documentation) is evidenced by G1 + G2 + the schedule check; missing evidence = "not checked" | W48 |
| G5 | Norm coverage register | ЕГФНТД (free official texts) | For each object type in Order 114 waves 1–2, the SP RK / СН РК that apply, which clauses are checkable from an IFC, and their status (implemented / can check / process / pending_source). 24 official texts downloaded to data/sprk (fire, residential, public, admin, multifunctional, preschool, school СН, healthcare, lighting, thermal, climate, roofs, water, HVAC); СП РК 3.02-111 (schools) link is 404 on ЕГФНТД. Output: standards/kz/norm-register.yaml (verbatim quotes, line refs, checkable class) + docs/standards/norm-register.md (Codex task running). Owner review | W48 |
| G6 | Norm checks from the register | Clause texts from G5 | Checks for the checkable clauses, by priority of wave-1 objects (schools, healthcare, public buildings): room areas and heights, corridor and door widths, stairs, evacuation, accessibility, natural light ratios, thermal envelope properties. Each cites document, edition, clause; advisory until G-10 | W49–W50 |
| G7 | Expert conclusion | All findings | A report in the shape of an expert's remarks: per project section (АР, КЖ, ОВ, ВК, ЭО …), each remark with clause, element, evidence and what to fix; summary verdict. Structure follows Order 225 of 5.05.2026 п. 6 and п. 10 (in force from 1 Jul 2026; it replaces Order 305): basic data, a per-section assessment, then conclusions with the ТЭП, the responsibility level and the СЗЗ. Violations cite the norm. Axiom labels this a pre-check, not a conclusion. Source: [kz-expert-conclusion-form.md](../standards/kz-expert-conclusion-form.md) | W49 |

Exit gate 8 (added): on one real wave-1-type model set, an engineer compares Axiom's expert conclusion with their own review and confirms ≥ 90 % of the remarks are real and no blocking issue they found is missing.

Later (after the pilot, owner decision 2026-12-13): 2D documentation reading — vector PDF sheets (title block, room tags, marks, grid axes, level marks) against the model, explanatory note ТЭП, DXF/DWG, OCR of scanned sheets, СПДС drawing rules.

## Owner actions (blocking the exit gate)

1. A Kazakh BIM specialist reviews the Прил. Е → IFC mapping and the KZ-FIRE / kz_mgn clause table (G-10).
2. A Gosexpertiza meeting: get their model checklist (G-11).
3. One design institute and two of their wave-1 models under NDA (G-40, G-42).
4. Run the Revit and Archicad preset exports and the BCF round trip on a machine with both tools (W46). The lead prepares the scripts.
5. Ask KazNIISA about licence terms for KZ-TIMSO, so IEC 81346 and KZ-EXT checks can be added.
6. Review the G5 norm register: which norms apply to the first pilot's object type (school, clinic, public building).
