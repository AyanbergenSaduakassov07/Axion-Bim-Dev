# СП РК 1.02-117-2018 — expertise of information models: requirements vs Axiom

Source: СП РК 1.02-117-2018 «Порядок проведения экспертизы информационных моделей», official free text from ЕГФНТД (new-shop.ksm.kz), Russian part. In force from 2018-12-13 (приказ КДСЖКХ МИР РК № 256-НҚ). Read 2026-12-02. Clause numbers are quoted as printed. The text is not committed. Provenance format follows [standards/kz/sources.yaml](../../standards/kz/sources.yaml); context is phase S1 in [plan.md](plan.md).

## 1. Summary

1.02-117 sets the procedure for complex non-departmental expertise (КВЭ, Госэкспертиза) of projects produced with BIM (ТИМСО). It covers new build and alteration of industrial and civil objects; engineering and transport infrastructure is excluded (п. 1.3), and outside the exclusive competence of КВЭ it is only a recommendation (п. 1.4). The submission is an "information model for expertise" (ИМКВЭ): the electronic ТЭО/ПСД documents plus the building models (ЭМ СО) in IFC and in native format (п. 3.5). At acceptance the expert organisation checks completeness and "correctness" of the models: IFC per ISO 16739 (п. 7.2.1), a base model with grid axes and levels plus one model per project section (п. 7.2.2), geometric and attribute content against the design assignment (п. 7.2.3), and attributes per the naming rules of the information-model norms (п. 7.2.4). A failed check returns the submission unreviewed (п. 7.3). During expertise, software checks file correctness, clashes, rooms and openings (п. 8.1). Remarks follow the КВЭ rules (Order 299); Annex А recommends BCF for two-way remarks. Annex Б (informative) lists the functions expertise software must or should have. The document defines no attribute lists, LOD/LOI tables or pass/fail thresholds of its own. It points to the norms on information models for pre-design and design stages (п. 7.2 Примечание 2, п. 7.2.4), i.e. СП РК 1.02-114 (Annex Е LOI, already in the KZ ИТЗ pack).

Text quirk: two clauses are numbered 7.2 (the first, on completeness per the КВЭ rules, is glued to the end of 7.1). Below, "7.2 (first)" and "7.2 (second)" tell them apart.

## 2. Requirements and Axiom status

Status legend. `checks today`: Axiom does this now; code path named and verified by `git grep` on 2026-12-02 (rows 7.2.2, 8.1 (2), Б.1 13 and 15 re-verified 2026-12-04). `insufficient_data` (G-11): the 117 text itself decides nothing for the item (it states a function, no value, table or threshold), so Axiom reports it as undecided and names the input under "Decidable after" (D-59 convention), never as passed. Closed 2026-12-22. `process`: organisational or manual; not checkable in a model.

### 2.1 Normative clauses (sections 1–8, Annex А)

| Clause | Requirement (RU term) | Axiom status |
|---|---|---|
| 1.3 | Applies to industrial and civil buildings, new and altered; excludes engineering and transport infrastructure (объекты инженерной и транспортной инфраструктуры) | `process` — informs the profile scope: pack `object_types: [building]` in `standards/index.yaml` already matches |
| 1.4 | Outside the exclusive competence of КВЭ the document is a recommendation (рекомендательный характер) | `process` |
| 3.5, 5.1 | ИМКВЭ must contain the models in IFC **and** native format; they are the basis of the drawings (исходный формат, графическая часть ЭТЭО/ЭПСД) | `process` — Axiom reads IFC only; presence of the native file is a portal completeness item |
| 3.17 | Electronic documents are signed with ЭЦП (электронная цифровая подпись) | `process` |
| 3.18 Примечание, 3.20 Примечание 2 | Model detail matches the life-cycle stage and the task (степень детализации, соответствующая стадии ЖЦ) | `insufficient_data`. Today the KZ ИТЗ pack v0.2 is one pack for stages `design, working` because СП РК 1.02-114 Прил. Е is one table for П/РП/РД. Decidable after: a source text (or the Gosexpertiza checklist, G-11) that gives a per-stage detail table, then stage-specific IDS packs (M) |
| 7.1 | Upload of documents and models through the КВЭ Portal, or via the customer's system integrated with it (Портал, Order 670) | `process` — Axiom has no Portal/Qportal connector (owner action 2 in plan.md) |
| 7.2 (first) | Completeness and composition of ИМКВЭ per the КВЭ rules, Order 299 (комплектность и состав; from 1 Jul 2026 Order 240) | `process` |
| 7.2 (second) | At acceptance, models are checked for correctness against ТИМСО requirements (проверка корректности ЭМ СО) | `checks today` (umbrella): the audit + gate pipeline; detailed rows below |
| 7.2.1 | Models submitted in IFC per СТ РК ISO 16739 / ISO 16739:2013 (формат IFC) | `checks today`: schema gate in `src/axiom/services/uploads.py` (accepts IFC2X3, IFC4, IFC4X3; rejects drafts IFC4X1/X2); EXPRESS/schema conformance in `src/axiom/conformance.py` (ifcopenshell.validate); 54 ported buildingSMART rules in `src/axiom/rules/bsi*.py` |
| 7.2.1 | Native format allowed only as extra reference material (дополнительный справочный материал) | `process` |
| 7.2.2 | A base model with the coordination grid axes and levels exists (базовая ЭМ … по координационным осям и высотным отметкам) | `checks today` (advisory): `_base_grid` in `src/axiom/coordination.py` warns when no model has an IfcGrid with tagged U and V axes, when storeys lack elevations, or when storey elevations differ between models. A designated base model is not modelled yet (open question 3) |
| 7.2.2 | Models for each project section, in the composition required by state norms (ЭМ по разделам проекта) | `checks today` (advisory): `model_sections` in `src/axiom/coordination.py` and `src/axiom/services/coordination.py` reports missing sections from the customer's ИТЗ list and models without a section tag, including model records awaiting their first delivery. The options come from СП РК 1.02-111-2017 Прил. З, СП РК 1.02-113-2018 «Обозначения и сокращения», СП РК 1.02-114-2018 табл. Е.5, and СП РК 1.02-119-2019 табл. В, строка 5. |
| 7.2.3 | Geometric and attribute content checked against the design assignment (наполнение … в соответствии с заданием на проектирование) | `checks today` for whatever the assignment states as IDS: IDS 1.0 engine `src/axiom/ids/adapter.py`; draft KZ pack `standards/kz/itz-template-buildings.ids` (СП РК 1.02-114 Прил. Е). Gap: no ИТЗ → IDS builder per project (S1 work item) |
| 7.2.4 | All structural, architectural and MEP elements carry characteristics and attributes per the naming rules of the information-model norms (характеристики и атрибуты согласно Правилам наименования) | `checks today` (partial): KZ ИТЗ pack v0.2 checks Прил. Е attributes for walls, doors, windows, slabs, ceilings, curtain walls, beams/columns, footings, rebar; MAT-001 material and CLS-001 classification in `builtin.py`. Pack is `draft`, IFC mapping unreviewed by a KZ specialist; "Правила наименования" (element naming) is not identified or checked — open question 2 |
| 7.2.4 | Extra attributes allowed per the design assignment (дополнительные характеристики) | `checks today`: customer IDS files run through the same IDS engine |
| 7.3 | On nonconformity at acceptance: refusal notice, return without review, listing what is missing (отказ в приеме … с указанием недостающих материалов) | `checks today` (the decision input): gate decision accepted / accepted_with_comments / undecided / rejected per model and project (`src/axiom/coordination.py` `DECISION_RANK`, `worst_decision`) with the findings list in JSON/CSV/HTML/BCF reports. Sending the notice is `process` |
| 8.1 (1) | Control of correctness of the supplied model file (контроль корректности предоставленного файла) | `checks today`: `conformance.py`, bSI rules, GEO-001 body representation, GEO-002 GlobalId unique, GEO-003 stray placement, SPA-001 spatial containment (`builtin.py`) |
| 8.1 (2) | Check against norms: rooms, openings, clashes, intersections (проверка помещений, проемов, коллизий) | Clashes: `checks today` — hard and clearance clashes, within and across models (`src/axiom/clash/__init__.py`, `src/axiom/services/clash.py`); objects in front of doors and windows (`openings` mode, `src/axiom/clash/openings.py`); room counts and areas against a customer programme (`axiom rooms`, `src/axiom/rooms.py`). Rooms and openings against norm values: `insufficient_data`. Decidable after: the room/opening rules from building codes (СП РК texts not in the repo) are supplied and encoded per object type (L) |
| 8.1 (3) | Visual assessment: property data, distance measurement, ergonomics, emergency safety (визуальная оценка) | `process` (expert judgement). Supported by the web viewer: property inspection, measure, section (`apps/web/src/viewer/`) |
| 8.1 (4) | Drawings match the models (соответствие графической части проекта представленным ЭМ СО) | `insufficient_data`. Decidable after: drawings (PDF/DWG) can be ingested and mapped to model views; Axiom ingests neither today (L) |
| 8.1 (5) | Other necessary checks (иные необходимые проверки) | `process` |
| 8.2, 8.2.1 | Experts issue motivated remarks; customer fixes them within the КВЭ deadlines (мотивированные замечания) | `process`; supported: BCF 3.0/2.1 export `src/axiom/report/bcf.py`, BCF import `src/axiom/report/bcf_import.py` |
| 8.3, 8.4 | Duration and the form of the expert conclusion follow Orders 299 and 305 (from 1 Jul 2026: Orders 240 and 225, see [kz-expert-conclusion-form.md](kz-expert-conclusion-form.md)) | `process` |
| 8.5 | The ИМКВЭ version the conclusion was issued on goes back with the conclusion; a corrected model after a negative conclusion is a new expertise (версия ИМКВЭ) | `checks today` (supporting): file SHA-256 per revision (`axiom.extract.file_sha256`), revision diff `src/axiom/revision/diff.py` (`axiom compare`). Delivery is `process` |
| Annex А2, Примечание | BCF recommended for two-way remarks (формат BCF … двустороннего комментирования) | `checks today`: BCF export and import as above. Annex А3 describes BCF 1.0–2.1 file structure; Axiom writes 3.0 and 2.1 |

### 2.2 Annex Б, table Б.1 — functions of expertise software (informative)

"Mandatory/recommended" is the column in Б.1. Status here means: does Axiom have the function.

| Б.1 item | Function | Б.1 | Axiom status |
|---|---|---|---|
| 1 | Formats: IFC; native | IFC mandatory, native recommended | IFC `checks today` (`uploads.py`); native `process` (not planned) |
| 2 | IFC 2x3, IFC 4 | mandatory | `checks today`: both accepted, plus IFC4X3 (`uploads.py`) |
| 3 | Merge (federate) models | mandatory | `checks today`: viewer loads several revision files into one scene (`apps/web/src/viewer/viewer.ts`); cross-model clash and `coordination.check` |
| 4 | Compare models | mandatory | `checks today`: `axiom compare`, `src/axiom/revision/diff.py`, `apps/web/src/pages/ComparisonView.tsx` |
| 5 | Visualise model | mandatory | `checks today`: `apps/web/src/viewer/` |
| 6 | Navigate model | mandatory | `checks today`: `ViewControls.tsx`, `SectionControls.tsx` |
| 7 | Group elements by property values | mandatory | `checks today`: `src/axiom/quantities/aggregate.py` groups quantities by the value of a selected IFC property set and property. The quantities API exposes the same grouping in JSON, CSV and XLSX. |
| 8 | Split model into elements (walls, doors, windows) | recommended | `checks today`: element-level extraction and explorer |
| 9 | Show selected elements only | mandatory | `checks today`: `isolate()` in `viewer.ts` |
| 10 | Intersection (clash) check | mandatory | `checks today`: `src/axiom/clash/` |
| 11 | Intersection under modification/animation | recommended | `insufficient_data`. Decidable after: a 4D schedule/animation input exists; out of scope today (L) |
| 12 | Permissible distance (offset) check | mandatory | `checks today`: clearance clashes up to `MAX_CLEARANCE_M = 2.0` m (`clash/__init__.py`) |
| 13 | Objects in front of door/window openings | recommended | `checks today`: clash mode `openings` (`src/axiom/clash/openings.py`) boxes both faces of each IfcDoor (1.0 m deep) and IfcWindow (0.3 m) and reports elements inside; host wall and co-fillings excluded. Fixed depths, not swing arcs |
| 14 | Consistency of properties between objects | mandatory | `checks today` with project-configured advisory comparisons on IFC pairs in `src/axiom/rules/property_consistency.py`. See the [customer example](#24-project-property-consistency-example). |
| 15 | Room programme: counts per type/name/category, total area in range | recommended | `checks today`: `axiom rooms MODEL.ifc --programme rooms.csv` (`src/axiom/rooms.py`) matches IfcSpace Name/LongName globs and checks count and NetFloorArea (else GrossFloorArea) ranges; in the app via Overview → Room programme (`POST /api/v1/revisions/{id}/rooms`) |
| 16 | Required number of objects in rooms | recommended | `insufficient_data`. Decidable after: a per-room-type table of required objects is supplied (norm text or customer ИТЗ); the element-in-space relation is available (M) |
| 17 | Architectural vs structural model match (walls, slabs, stairs, openings) | recommended | `insufficient_data`. Decidable after: Gosexpertiza states the match criteria and tolerances (G-11); 117 gives none (L) |
| 18 | Accessibility for low-mobility groups (МГН) | mandatory | `checks today` (partial, advisory with the KZ building pack). `src/axiom/rules/kz_mgn.py` applies СП РК 3.06-101-2012 §§4.3.2.4 and 4.3.2.14 (0.90 m clear width for doors marked accessible in IFC, with overall width as an upper bound), §4.3.2.22 (1.20 m ramp flight clear width), and §4.3.2.30 (5% longitudinal slope from a plane-angle property or a straight 3D axis). Constrained-site eligibility for the 8% allowance requires review. Manual checks include accessible route continuity and evacuation widths (§4.2.3), sports wheelchair allowances (§4.3.2.4), entrance and ramp landings (§§4.3.2.2, 4.3.2.21), thresholds (§4.3.2.5), tactile cues (§§4.3.2.3, 4.3.2.19, 4.3.2.21, 4.3.2.32), spiral ramp exceptions (§4.3.2.20), and handrails (§§4.3.2.25, 4.3.2.33–4.3.2.37). |
| 19 | Evacuation path length | recommended | `insufficient_data`. Decidable after: the evacuation-length norm values (СП РК text not in the repo) are supplied and an egress route model exists (L) |
| 20 | Visualise check results | mandatory | `checks today`: findings focus in `apps/web/src/pages/Quality.tsx`, BCF viewpoints |
| 21 | Report forms: BCF; XLSX | BCF mandatory, XLSX recommended | `checks today`: BCF (`src/axiom/report/bcf.py`) and XLSX findings report with summary (`src/axiom/report/__init__.py`). |
| 22 | Export of volumes and quantities | mandatory | `checks today`: `axiom quantities`, `quantities/export.py` (CSV), JSON |
| 23 | Units: length, width, thickness, height, perimeter, area, volume, weight, slope, diameter, count | mandatory | `checks today` (partial): values from Qto base quantities scaled to SI (m, m², m³, kg) plus element count and geometric volume; slope, diameter, thickness only when the model's Qto carries them |
| 24 | Quantities structured by a classifier | mandatory | `checks today`: group by `classification` (`aggregate.py`). Classifier codes are not validated (CLS-001 checks presence only) |
| 25 | Export formats: XLSX; XML | XLSX mandatory, XML recommended | XLSX `checks today`: grouped quantities (`src/axiom/quantities/export.py`) and findings (`src/axiom/report/__init__.py`). Recommended XML export remains pending. |

### 2.3 Counts

| | checks today | insufficient_data | process |
|---|---|---|---|
| 2.1 normative (25 rows) | 12 | 2 | 11 |
| 2.2 Annex Б (25 items) | 21 | 4 | 0 |
| **Total (50)** | **33** | **6** | **11** |

Rows with two parts are counted by their main status: 8.1 (2) as `checks today` (clash) with rooms/openings listed in gaps; Б.1 items 1 and 21 as `checks today`; Б.1 items 7, 18 and 23 as `checks today` (partial). 7.2.4 (first row) and 7.3 count as `checks today` with the gaps stated in the row.

### 2.4 Project property consistency example

This equality check is a **customer choice**. СП РК 1.02-117-2018 Annex Б, table Б.1, item 14 lists property consistency as a required software capability. The project specifies which properties to compare and how.

Save the example as `property-consistency.yaml` in a customer pack's directory. In that pack's entry in `standards/index.yaml`, add `property_consistency: property-consistency.yaml`. A standalone comparison pack uses `ids: []` and a `sources.yaml` containing `{}`. In Project Standards, select the jurisdiction and object type for that pack, then run or rerun the audit at one of its configured stages.

```yaml
door_host_fire_rating:
  relation: hosted_opening_filling
  left:
    ifc_class: IfcDoor
    property: Pset_DoorCommon.FireRating
  right:
    ifc_class: IfcWall
    property: Pset_WallCommon.FireRating
  comparator: equal
  source: "Customer example requiring the same fire rating label on the door and host wall."
```

The file accepts YAML or JSON. Keys identify rules within the pack. Each endpoint accepts an IFC class (including subclasses) and a `pset.property` path. Each relation fixes the endpoint direction.

| Relation | Left → right |
|---|---|
| `hosted_opening_filling` | Filling → host through `IfcRelFillsElement` and `IfcRelVoidsElement` |
| `IfcRelAggregates` | Parent → direct child |
| `IfcRelContainedInSpatialStructure` | Spatial container → directly contained object |

`equal` compares scalar values exactly, including case for text. `left_ge_right` and `left_le_right` compare finite numbers. Use properties with the same units for numeric comparisons. The check reads IFC values as stored, including inherited type properties. Missing or unusable values produce `insufficient_data` for the pair. Pair outcomes appear in the audit as advisory findings and counts. They are excluded from the delivery gate, required-check completeness and MHI.

## 3. Proposed Gosexpertiza pre-check profile

Goal: the designer runs the same checks the expert runs at acceptance (п. 7.2–7.3), before uploading to the Portal, so the submission is not returned unreviewed. The profile is a pack in `standards/index.yaml` (jurisdiction KZ, object_types building, stages design/working) that bundles existing checks; nothing below is new code except where marked.

| Stage | Check (existing) | 117 clause | Gate effect |
|---|---|---|---|
| A. File intake | IFC schema gate (`uploads.py`); conformance (`conformance.py`); bSI rules (`rules/bsi*.py`); GEO-002 | 7.2.1, 8.1 (1) | Blocking: unreadable or non-conforming IFC → rejected |
| B. Model structure | SPA-001, SPA-002, GEO-001, GEO-003 | 7.2 (second), 8.1 (1) | Blocking for SPA-002/GEO-002 class failures; others advisory |
| C. Federation | `coordination.check` (units, georeferencing, storey levels across discipline models) | 7.2.2 | Blocking on unit/georef mismatch; storey drift advisory |
| C. Section coverage | `coordination.model_sections` (model tags against the customer's required sections) | 7.2.2 | Advisory |
| C+. Base model | IfcGrid axes + storey elevations across models (`_base_grid`) | 7.2.2 | Advisory |
| D. Content | KZ ИТЗ pack (`standards/kz/itz-template-buildings.ids`) + the project's own IDS from the design assignment | 7.2.3, 7.2.4 | Blocking only once the pack is `verified`; while `draft`, findings are advisory (S0 rule: no blocking on unverified sources) |
| E. Coordination | Hard clashes within and across models; clearance clashes | 8.1 (2), А2 task 2, Б.1 10/12 | Advisory: experts issue clashes as remarks (8.2), not as acceptance refusal |
| F. Output | Gate decision + JSON/CSV/HTML report + BCF 2.1/3.0; quantities CSV grouped by classification | 7.3, 8.2, Б.1 21/22/24 | — |

Stays manual (the designer or the Portal): native-format file and ЭЦП (3.5, 3.17), Portal upload (7.1), document completeness per Order 299 (7.2 first), selecting the required sections and verifying the scope of each section model (7.2.2), visual and expert judgement (8.1 (3), (5)), drawings vs model (8.1 (4)), deadlines and conclusion form (8.2–8.4).

Certificate wording: "pre-check against СП РК 1.02-117-2018 п. 7.2.1–7.2.4 and 8.1 as listed; not a Госэкспертиза conclusion".

## 4. Open questions for Gosexpertiza / a KZ BIM specialist

1. Which IFC versions does acceptance take today? п. 7.2.1 cites ISO 16739:2013 (IFC4 ADD1), Б.1 lists IFC 2x3 and IFC 4. Is IFC4X3 (ISO 16739-1:2024) accepted? Is there an MVD (Reference View / Coordination View 2.0)?
2. "Правила наименования" in п. 7.2.4: which document and clause? СП РК 1.02-114, 1.02-115 or 1.02-116? Do they cover element names, file names, or both?
3. Base model (п. 7.2.2): must it be a separate IFC file, or can grids and levels live in the architectural model? Which grid representation is expected (IfcGrid)?
4. Which project sections (разделы) must each have a model, per object type and stage (ТЭО vs ПСД)? Is this list published?
5. What does the acceptance "correctness" check (п. 7.2 second) actually run — a written checklist, a Solibri/Navisworks ruleset? Can Axiom get it (owner action 2)?
6. Are clashes a ground for refusal at acceptance (п. 7.3) or only remarks during expertise (п. 8.2)? Any tolerance or LOD threshold (Q&A says LOD 200 suffices for clashes)?
7. Remarks format: does the Portal accept or issue BCF, which version (Annex А3 describes up to 2.1)?
8. Is 1.02-117 (2018) still current, or superseded by later Госэкспертиза "Обязательный BIM" rules (2026-08-20 notice in `sources.yaml`)? Does Order 299 now reference it directly?
9. Classifier for quantity structuring (Б.1 item 24): which one (СТ РК 12006-2 based, КСИ, other)? Is there a machine-readable code list?
10. Accessibility (Б.1 item 18, mandatory): which МГН checks does the expert software run, and how does it establish accessible routes and exceptions?
