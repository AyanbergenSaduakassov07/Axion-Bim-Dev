# СП РК 1.02-111 / 112 / 113 / 115 / 116 — BIM series: requirements vs Axiom

Source: the Russian parts of the bilingual texts `data/sprk/SP_RK_1.02-111-2017.txt`, `-112-2018`, `-113-2018`, `-115-2018`, `-116-2018` (extracted from the PDFs next to them). The five texts are present locally; nothing here is taken from memory or from other sources. Read 2026-12-22. Clause numbers are quoted as printed. The texts are not committed (`data/sprk/` is not in git). The register ([standards/kz/norm-register.yaml](../../standards/kz/norm-register.yaml)) lists all five with `clauses: []`, `coverage: bim_reference`, `status: unverified`, so it holds no clause text for them; every quote below comes from `data/sprk/`. Same method as [kz-sp-rk-1.02-117.md](kz-sp-rk-1.02-117.md); plan row: [w62 plan](../p25/w62-ifc-engine-completion-plan.md) §3 row 14.

Not verified by a KZ BIM specialist. The classification is an engineering reading of the text, not an interpretation of the norm.

## 1. Summary

| Document | Text present | Printed clause numbers | Nature | Weight for Axiom |
|---|---|---|---|---|
| 1.02-111-2017 (ТИМСО in a design organisation) | yes | yes (Russian part) | recommendatory (п. 1.3) | medium: PIM content, collision-free PIM, organisation standard example |
| 1.02-112-2018 (life cycle, part 1) | yes | yes | concepts and process | low: vocabulary (LOD/LOI/LOA), handover |
| 1.02-113-2018 (life cycle, part 2, pre-design) | yes | **no**: auto-numbering is lost in the text, cited as heading + printed page | requirements on the ЭМ | high: IfcSpace rules, coordinates, IFC export |
| 1.02-115-2018 (CDE rules) | yes | yes | process plus naming and status codes | high: file naming, IFC schema, statuses |
| 1.02-116-2018 (drawing documentation) | yes | yes | drawing and specification form | low: concerns paper output, not the model |

Texts missing: none. The plan's note that a text is missing refers to СП РК 3.02-111, a different document.

Pattern: only 115 (7.2.3.10, 7.2.4.4) and 113 (heading "Основные принципы электронной модели") state an IFC requirement as such. 111 and 112 are recommendations and process. 116 does not constrain the IFC at all.

Status legend (as in the 117 map): `checks today` (code path named, present in the tree at cdd207b), `can check` (no code yet; size S/M/L), `process` (organisational or manual), `n/a` (concerns drawing or native-CAD form, not an IFC engine).

## 2. СП РК 1.02-115-2018 — CDE rules

| Clause | Requirement (quoted) | Axiom status |
|---|---|---|
| 6.4 | "Руководитель группы отвечает за выпуск информационных контейнеров" | `process` |
| 6.5.2 | "Координатор отвечает за пространственную координацию и проверки на коллизии." | `checks today`: `src/axiom/clash/` (`__init__.py`, `openings.py`, `zones.py`, `insulation.py`), `src/axiom/coordination.py`; the role itself is `process` |
| 6.6 | нормоконтроль: "проверку на соответствие выпускаемых моделей и чертежей нормам и стандартам, а также на наличие соответствующих статусов соответствия у каждого информационного контейнера" | model conformance: `checks today` (`src/axiom/conformance.py`, `src/axiom/rules/`); statuses per container: `can check` (S) |
| 6.8.1 | "рекомендуется использовать ПО для проверки сводных моделей на коллизии и на соответствие стандартам, например, наименование слоев, элементов, наличие тех или иных метаданных" | `checks today` for collisions and metadata (clash, IDS: `src/axiom/ids/adapter.py`); layer names `n/a` |
| 6.8.3 | "Данные, не прошедшие проверку, должны быть возвращены исполнителю для устранения замечаний." | BCF export/import: `checks today` (`src/axiom/report/bcf.py`, `bcf_import.py`) |
| 7.2.1.4 | four areas, three checkpoints (В работе, В общем доступе, Опубликовано, Архив) | `process` |
| 7.2.2.4 | "Каждый файл модели должен содержать только ту информацию, за которую отвечают те или иные проектировщики." | `can check` (M): one discipline per file, from element types vs declared discipline |
| 7.2.2.8-7.2.2.13 | version control: minor 1.1, 1.2; drafts P1.1; major number grows on transfer to shared | revision diff exists (`src/axiom/revision/diff.py`); numbering scheme `can check` (S) on file names |
| 7.2.3.10 | all data from status S2 on, 3D models "в формате IFC 2x3, IFC4 Add2 или более новом" | `checks today`: schema gate in `src/axiom/services/uploads.py` accepts IFC2X3, IFC4, IFC4X3_ADD2 and rejects the rest |
| 7.2.3.15-7.2.3.16 | avoid duplicated information, create it once | `can check` (M): duplicate GlobalId is `checks today` (rule GEO-002 "GlobalId is unique", `src/axiom/rules/builtin.py`); duplicated geometry across disciplines `can check` (L) |
| 7.2.4.4 | published snapshot "в формате IFC 2x3 или IFC4 Add2 или более новом" | same as 7.2.3.10 |
| 8.1.2.1-8.1.2.3 | fields joined by "-", the hyphen is forbidden inside a field; description after "_"; Latin capitals, no spaces or special characters | `can check` (S): regex on the uploaded file name |
| 8.3.3.2, Таблица 2 | file name = 7 mandatory fields (Проект, Автор, Объем или система, Уровни и расположение, Тип, Роль, Порядковый номер) plus optional ones; example `PR1-XYZ-01-01-M3-A-0001` | `can check` (S) |
| 8.4.1.6, 8.4.2.3, 8.4.3.5 | project code 2-6 characters; author code 3-12 (БИН recommended); volume/system code 1-2 ("ZZ" = all) | `can check` (S) |
| 8.4.4.2, Таблицы 5, 6 | type codes (M3 for a 3D model, DR drawing, SP specification, etc.) | `can check` (S) |
| 8.4.5, Таблица 7 | role codes (A_ architect, S_ structural, etc.) | `can check` (S); useful for the discipline guess in `model_sections` |
| 8.4.6.1 | classification per СТ РК ISO 12006-2 and the СТ РК ISO 81346 series | `checks today` in part: rule CLS-001 "Element has a classification reference" (`builtin.py`); the specific system is `can check` (M) |
| 8.4.10, Таблица 8 | status codes S0, S1, S2, S3, S4, S6, S7, D1-D4, A, B, CR | `can check` (S) on file name; transitions `process` |
| 8.5.1.6 | list of data-quality checks (а-и) | partly `checks today` via the rules in `src/axiom/rules/`; not mapped item by item here |
| 8.3.4.2 | "Общая длина всех обозначений не должна превышать 64 символов." (layer containers) | `n/a` (layers are native-CAD) |
| 9.x | security, access control, backup | `process` |

Not mapped: appendices А-Д (document schedule and examples) were not read clause by clause.

## 3. СП РК 1.02-113-2018 — pre-design stage (no printed numbers; heading + page)

| Heading (page) | Requirement (quoted) | Axiom status |
|---|---|---|
| Основные принципы электронной модели (p.8) | "Основой обмена ЭМ между заказчиком и исполнителем является открытый и нейтральный формат «IFC»" | `checks today`: IFC only, schema gate in `uploads.py` |
| Основные принципы (p.8) | classification per СТ РК ISO 12006-2, coding per СТ РК ISO 81346 | as 115 8.4.6.1 |
| Документ описания ЭМ (pp.8-9, 32) | each published model comes with a model description document | `process` |
| Уровень потребности в информации (p.9) | "ЭМ на данной стадии должна быть представлена в трехмерной форме и корректно выгружаться ... в формат «IFC»." | body geometry: `checks today` (rule GEO-001 "Element has a body representation") |
| Моделирование пространств (pp.11-14) | "Обязательно, чтобы пространства (помещения) не перекрывались (пересекались)" | `can check` (M/L): IfcSpace overlap by geometry |
| Моделирование пространств | "Моделированию подлежит каждое пространство (помещение) площадью более 0,5 м2" | `can check` (M): area from `src/axiom/rooms.py` quantities |
| Атрибуты пространств (p.15) | "Минимальным требованием ... является передача идентификационного номера пространства (помещения) и его функциональное назначение." Later stages: "идентификаторы должны быть уникальными" | `checks today` in part: `axiom rooms` reads IfcSpace Name/LongName; uniqueness of the identifier `can check` (S), or IDS |
| Версионирование пространств (p.16) | identifiers stay unchanged between versions | `can check` (S): `src/axiom/revision/diff.py` matches by GlobalId |
| Площади и объемы (pp.16-17) | net and gross areas, volumes, must export correctly to IFC | `checks today`: `axiom rooms` ranges on NetFloorArea, else GrossFloorArea |
| Обмен данными пространств (p.18) | "Исполнитель должен предоставить пространства (помещения, зоны) с идентификационными номерами, функциями, площадями и объемами в формате IFC последней версии" | as above; "последней версии" is stricter than the schema gate, which accepts IFC2X3 |
| ЭМ АР, базовая точка (p.27) | positive XY, no state coordinate system, unit mm recommended and stated in the EIR, Z = actual elevation, system changed only with approval of all parties | length unit equality across models: `checks today` (`src/axiom/coordination.py`, `length_unit`, `_base_grid`); the other points `can check` (M) |
| ЭМ АР, уровни (p.28) | "В ЭМ АР каждый уровень (этаж, отсек или его часть) должен содержать плиту перекрытия ниже уровня (чистого пола)" | `can check` (M) |
| ЭМ АР, уровни (p.29) | "Высотная отметка уровня (этажа) в ЭМ должна быть такая же, как и на получаемых из ЭМ АР чертежах" | `n/a` for IFC alone (needs the drawing); storey names and elevations unique: `checks today` (rule SPA-002) |
| ЭМ АР, типы элементов (p.30) | no need to model inner layers, unify to total thickness; opening sizes nominal | `can check` (S): no rule penalises layered walls, so nothing to enforce |
| ЭМ АР, публикация (p.31) | "исполнитель должен убедиться, что вся необходимая геометрическая и атрибутивная информация передалась корректно" | `checks today` in part: rules GEO-001, SPA-001 ("Element is contained in the spatial structure"), MAT-001 |
| ЭМ АР, публикация (p.31) | other disciplines not included in the published ЭМ АР | `can check` (M) |
| ЭМ АР, в работе (p.32) | the model in "в работе" "не обязана проходить через расширенный процесс оценки качества" | `process` (affects which gate Axiom runs on which area) |
| ЭМ КР (pp.36-38) | "Строительные элементы (конструкции) должны быть смоделированы таким образом, чтобы местоположение, имя, тип, геометрия и содержимое конструкций ... были корректно выгружены ... в открытый формат IFC." | `checks today` in part: GEO-001, MAT-001 for structural elements; IFC entity vs tool class (wall modelled as wall) `can check` (M) |
| ЭМ КР (p.38) | identification numbers kept by editing objects, "а не способом их удаления и создания новых" | `can check` (S): GlobalId stability in `revision/diff.py` |
| ЭМ КР (p.38) | classification per СТ РК ISO 12006-2 | as above |
| Слои (p.33) | layers are not mandatory | `n/a` |

Not read: pages on the inventory model ЭМИСО accuracy levels 1-3, landscape ЭМЛ, reconstruction sections beyond the quoted headings, role sections and appendices. They are not mapped.

## 4. СП РК 1.02-111-2017 — ТИМСО in a design organisation (recommendatory, п. 1.3)

| Clause | Requirement (quoted) | Axiom status |
|---|---|---|
| 1.3 | "Положения настоящего свода правил носят рекомендательный характер" | no rule here may be `blocking` on this document alone |
| 5.6, 5.7 | the EIR is mandatory; it defines which PIM components are produced at each stage "включая уровень спецификации (детализации)" | `checks today` in part: IDS packs (`src/axiom/ids/adapter.py`, `standards/kz/itz-template-buildings.ids`) carry the required information per stage |
| 5.19 | PIM "должна быть передана" to the customer | `process` |
| 7.6, Таблица 1; 7.7, Таблица 2 | model levels; modelling stages 001-009 and 101 | `process` (stage vocabulary) |
| 7.10 | "Каждый функциональный элемент ... должен содержать набор атрибутов и характеристик, необходимых для осуществления строительства." | `checks today` via IDS and rules MAT-001, CLS-001; the full attribute set is project-specific |
| 7.11 | after collision resolution no intersections between structural and architectural elements, between structural elements and engineering systems, or between engineering subsystems | `checks today`: clash engine (`src/axiom/clash/`); pair set per section `can check` (S) |
| 9.4, example 5.1, 5.2 | IFC "версии 2х3 и выше" | `checks today` (schema gate) |
| 9.4, example 5.4 | automated check of level, layer, material and family names, presence of rooms and spaces, enclosure of rooms by walls; types "свободное пространство перед дверьми/окнами", "максимальная длина пути эвакуации" | spaces and containment: `checks today` (SPA-001, `rooms.py`); clearance in front of doors `can check` (L); evacuation path length `can check` (L); layer and family names `n/a` |
| 9.4, example 5.4 | visual check of units, orientation, base point and survey point | `checks today` in part (length unit, `_base_grid`) |
| 9.4, example 5.6.1 | file name `XX_YY_ZZZZ_MMMM_NNN` (object code, section number, level, project section per Прил. З, version) | `can check` (S); the section code list feeds `model_sections` in `src/axiom/coordination.py` (the 117 map names Прил. З as its source) |
| 9.4, example 5.9; 10.1-10.3 | federated model: one coordinate system, no duplicated discipline models, architectural and structural models | `checks today` in part (`coordination.py`: units, base grid, section completeness); duplication `can check` (L) |
| Прил. Д, Е, Ж | collision-check card, collision log, change log | BCF issues cover the log (`report/bcf.py`); change log `checks today` in part (`revision/diff.py`) |

Not mapped: other appendices (А TIDP, Б MIDP, В folder structure, Г LOD table, И model division) and the BEP content example (8.x).

## 5. СП РК 1.02-112-2018 — life cycle, part 1

| Clause | Requirement (quoted) | Axiom status |
|---|---|---|
| 5.8 | "Уровень потребности в информации определяет детализацию и объем информации" | `process` |
| 5.9, 5.10, 5.11 | geometry = LOD, attributes = LOI, accuracy = LOA | vocabulary only; IDS packs and the LOIN panel in the web app carry it. No LOA check |
| 7.2.2 | tasks include "пространственная междисциплинарная координация и проверка на коллизии", expertise of models, quantity takeoff | `checks today`: `src/axiom/clash/`, `src/axiom/quantities/aggregate.py`; expertise: see the 117 map |
| 7.2.6 | uses of the model: documentation, quantities, "анализ коллизий" | as above |
| 7.4.2 | PIM goes to the AIM; the note names COBie and IFC | `checks today`: COBie export (`src/axiom/api/cobie.py`) |

Other clauses (scope 1.1-1.2, terms 3.1-3.38, stages 6.1, operation 8.x, liquidation 9.1) are descriptive and have no Axiom check. Appendix А was not read.

## 6. СП РК 1.02-116-2018 — design documentation

116 sets drawing and specification forms. It names СТ РК ISO 16739 (IFC) only in the list of normative references (п. 2) and puts no requirement on the model file.

| Clause | Requirement (quoted) | Axiom status |
|---|---|---|
| 5.2 | documentation "осуществляется на основе электронной модели, разработанной в трехмерной среде" | `n/a` |
| 5.6 | "Информация по возможности должна быть получена непосредственно из модели и атрибутов элементов модели." | `can check` (M): that drawings and specs trace to model data needs the drawing set, which Axiom does not read |
| 5.7 | where the norms disagree, a traditional sheet is allowed "с примечанием, что информация получена из модели не напрямую" | `n/a` |
| 6.1-6.4 | specification form with fields A-G (title, column and row identifiers, data cell, group headers, subtotals) | `can check` (S) for export: `src/axiom/quantities/export.py` and `aggregate.py` group and total; the form itself is `n/a` |
| 7.1.1.5, 7.2.1.5 | marks = type letters + serial number from 1, e.g. Б1, ПР1; "м" index for monolithic: Бм1 | `can check` (S): pattern on Mark/Tag; needs the project's convention |
| 7.1.1.7, 7.2.1.7 | drawings show openings, grooves, niches with sizes and references | openings clash exists (`src/axiom/clash/openings.py`); the drawing is `n/a` |
| 7.1.8.3-7.1.8.5 | ceiling explication, wall finish schedule as separate tables in the form of section 6 | `n/a` |
| 7.5.1.3 | the electrical section model "должна быть представлена электрооборудованием ... с указанием мест размещения, действительных габаритных размеров"; small equipment inside enclosures is described in the parameters of the main equipment | `can check` (M) |
| 7.1-7.6 remainder | scales (Таблица 1), sheet composition, mark and drawing forms per ГОСТ 21.xxx | `n/a` |

Sections 7.3-7.6 (water, HVAC, power, lighting) were skimmed by heading and grep, not read clause by clause.

## 7. Counts

Rows in sections 2-6 by the first status label in the Axiom column (script count, 68 rows): `checks today` 24, `can check` 21, `process` 8, `n/a` 8, mixed or described in prose 7. The 115 appendices and the unread 113 pages are not counted.

## 8. Open questions for a KZ BIM specialist

1. 113 prints no clause numbers in the text we hold. Is there an official numbered edition to cite?
2. 115 7.2.3.10 and 113 "последней версии": do they accept IFC2X3 for the shared area, as the schema gate does today?
3. 111 is recommendatory (п. 1.3). Which of its rules may block a delivery, and which only advise?
4. 113 requires that spaces do not overlap and that spaces above 0,5 m2 exist. Are these a gate for expertise, or only for the pre-design customer?
5. 115 file-name fields (Таблица 2): is the 7-field name mandatory for every project, or per project BEP?
6. Which classification (СТ РК ISO 12006-2 table set) is expected in practice for CLS-001?
