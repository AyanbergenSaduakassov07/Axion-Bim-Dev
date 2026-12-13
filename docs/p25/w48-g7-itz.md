# W48-G7 ИТЗ builder

The builder uses СП РК 1.02-114-2018, §4, пп. 7.4–7.7 and Прил. Д/Е, pp. 25–60, from the ЕГФНТД text in the local standards archive. The catalogue supports `building` (Здание) and the published stages П (Проект), РП (Рабочий проект) and РД (Рабочая документация). The existing KZ packs also scope their building requirements to `building`. КЖ selects the concrete and reinforcement rows, КР is the project's broader structural selector, and КМ/КМД select the steel rows. ЭЛ follows the title of Е.6. Kazakh labels reuse the app's Жоба, Жұмыс құжаттамасы, Сәулет, Конструктивтік and Ғимарат strings.

## Catalogue coverage

Every record identifies the edition, table and printed row or subsection. The stage column in Д selects narrative LOD text. The heading of Е applies its LOI list to П, РП and РД together. Е gives attribute names without numeric LOI grades. Table examples inform interpretation of attribute names and do not become required values.

| Table | Catalogue rows | IDS coverage |
| --- | ---: | --- |
| Д.1 | 11 | Geometry for all named architectural groups. The second Ограждение entry reads «LOD РП», so РД gets no railing LOD from this row. |
| Д.2 | 2 | Column and foundation geometry for the П/РП and РД columns. |
| Д.3 | 7 | Engineering systems geometry for all seven groups, each with П, РП and РД text. |
| Е.1 | 12 | Eleven selectors. Row 12 stays in the catalogue because «IfcObject» cannot identify the listed flashings, covers, reveals and cornices. Room dimensions, door frame/panel material, floor layer composition, roof material and equipment marks stay in the catalogue. |
| Е.2 | 7 | Six selectors. «Стержневые элементы металлические» stays in the catalogue because it shares IfcBeam/IfcColumn with the concrete group, and its material and section conditions refer separately to КМ/КМД. Sheet metal checks its name. Its material and section conditions stay in the catalogue. |
| Е.3 | 1 | System name. The selector covers IfcSystem and its IFC4 distribution-system class used by the MEP pack. |
| Е.4 | 26 | Seven selectors cover the common pipe, fitting, valve and sanitary groups and the three named equipment groups. Footnote 3 supplies the inherited common facets. Its fallback for elements with unlisted classes stays as a note because such elements lack a discipline-specific selector. The narrower subsections retain their attributes without adding narrower IFC checks. The insulation class is too broad to isolate pipe insulation, and generic IfcFlowTerminal cannot identify taps or mixers on its own. |
| Е.5 | 8 | Six selectors cover ducts, duct fittings, ventilation fittings, air terminals, ventilation equipment and heating equipment. The ventilation selector covers the shared IfcCondenser class once. Section 1 supplies common facets. Footnote 4 carries the Е.4 pipe, fitting and valve requirements into ОВ. Insulation and broad class selectors stay as source notes. |
| Е.6 | 7 | Six selectors. Sections 1 and 2 contribute a single board name/IP check. The two printed section 3 headings are cited by title. Cabinet-body material and compound cable/lamp attributes stay in the catalogue. |

All 20 Д rows are retained as geometry descriptions. IDS generation uses the Е mappings. Unmapped properties remain available in the catalogue, including quantities, compound attributes and conditional fields such as ГОСТ designation and supplier. The notes retain source text for ambiguous classes, quantities or conditions. The generator uses the existing MEP pack's IFC reading of «IfcPipe» as IfcPipeSegment, and «IfcHeater» / «IfcElectricHeater» as IfcSpaceHeater. It preserves the original terms in the catalogue. MEP occurrence selectors target IFC4/IFC4X3 wherever the old IFC2X3 schema lacks a corresponding occurrence class.

The endpoint returns each shared specification in the count for each selected section it serves. The IDS includes it once. The library uses content hashing for repeat submissions and its existing first-file default behavior. Use of the generated file in an audit follows the project's ordinary IDS-library workflow. The generated title carries `(draft)` for G-10. Annex Д/Е provide model information requirements. The G6 sheet list needs separate published sheet-composition sources.

The source catalogue lives in [standards/kz/itz-catalogue.yaml](../../standards/kz/itz-catalogue.yaml), the builder in [src/axiom/itz.py](../../src/axiom/itz.py), and the endpoints in [src/axiom/api/itz.py](../../src/axiom/api/itz.py). [App registration](../../src/axiom/api/app.py), [OpenAPI](../../apps/web/src/api/openapi.json) and [generated TypeScript types](../../apps/web/src/api/schema.d.ts) expose the API. The [builder tests](../../tests/test_itz_builder.py) cover the known answers, the project library integration and v0.2 parity. The [authorization matrix](../../tests/test_api_auth.py) covers both routes.

## Buildings v0.2 parity

For АР + КЖ at each of П, РП and РД, the generated IDS has 14 unique specifications and covers all 111 existing v0.2 facet, entity and IFC-version combinations. A comparison with the broader АР + КР selection also covers all 111 combinations at each stage, across 15 generated specifications. The comparisons include predefined type, cardinality and facet parameters. Generated specification names and identifiers follow the catalogue rows. Citations appear on both the specifications and the mapped facets.

| Difference | Source and classification |
| --- | --- |
| Adds an IfcTransportElement name check | Е.1 п. 11 «Оборудование» gives «IfcTransportElement» and «Наименование … Лифт». The source group was omitted by v0.2. |
| Adds an IfcPlate name check when КР includes steel | Е.2 «Изделия из листового металла» gives «IfcPlate» and «Наименование … Фасонка». The source group was omitted by v0.2. |
| Groups beams and columns in one IDS specification | Е.2 «Ригели, балки, колонны ж/б» lists «IfcBeam» and «IfcColumn» in the same row. This changes specification identifiers and counts. The applicability and name/material checks for each class are preserved. |
| Cites architectural and structural contributors to the shared wall and slab specifications | Е.1 п. 1 «Стена», Е.2 «Стены», Е.1 п. 4 «Пол» and Е.2 «Плита перекрытия». The existing wall and slab facets are preserved for АР + КЖ. With АР alone, the slab's `Material` facet is absent because Е.1 gives «Данные элементов пола(Наименование, толщина)», whereas Е.2 explicitly lists «Материал» for the structural slab. |

Е.1 п. 7 «Кровля» lists «Материал» with the example «Рубероид, металлочерепица и т.д.». The catalogue retains the attribute and the IDS follows the v0.2 mapping. Requiring material directly on IfcRoof would fail a roof whose component slabs carry the material. The IFC4 regression case covers this assembly.

## Questions for G-10

- Does Д.1 intentionally give Ограждение a second entry only for РП? How should the steel notes naming КМ/КМД relate to П, РП and РД in the project's ИТЗ?
- Should the same IFC entity selectors apply to each selected discipline's separate model, and which IFC classifications or material conventions distinguish concrete from steel, floor finish from structural slab, and MEP insulation from architectural insulation in a federated model?
- For «Уровень», when should the checker accept indirect containment through spaces or assemblies? For roof «Материал», which IFC associations on the roof or its components count?
- Confirm the ambiguous published IFC class names, the room number/name mapping, and units such as «Длина стержня … м3» and «Потери давления в системе … м3/ч». Confirm which project attributes and documentation are required by the reviewer. G-11 remains open for the Gosexpertiza checklist.
