# Form of the expert conclusion (КВЭ): source for G7

Status: read 2026-12-13 from adilet.zan.kz. Quotes are verbatim.

## Which orders are in force

| Order | Subject | Status |
|---|---|---|
| No. 225 of 5 May 2026 (reg. 38695), [adilet V2600038695](https://adilet.zan.kz/rus/docs/V2600038695) | Rules for drawing up expert conclusions (КВЭ of construction projects, КГЭ) | In force from 1 Jul 2026 (п. 4). Amended by No. 486 of 29 Sep 2026. Replaces No. 305 (2015) |
| No. 240 of 15 May 2026 (reg. 38739) | Rules for conducting КВЭ | In force from 1 Jul 2026. Replaces No. 299 (2015). Text not read yet |
| No. 205 of 27 Apr 2026 (reg. 38588) | Expert groups | Not read |
| No. 246 of 19 May 2026 (reg. 38756) | Accreditation of expert organisations | Not read |

СП РК 1.02-117-2018 п. 7.2 and 8.3–8.4 still cite Orders 299 and 305. Both orders were repealed from 1 Jul 2026, so read those references as Orders 240 and 225. A KZ specialist should confirm this (G-10).

## What a conclusion must contain (Order 225, п. 6, current wording)

> 6. Экспертные заключения по комплексной вневедомственной экспертизе проектов строительства содержат следующие минимальные данные:
> 1) основные данные по проекту строительства, содержащие: наименование проекта, сведения о заказчике, подрядчике (генеральном подрядчике), субподрядчиках, прилагаемые к проекту строительства исходные материалы и разрешительные документы, представленных заказчиком для комплексной вневедомственной экспертизы проектов строительства;
> 2) об оценке принятых проектных решений, содержащей: наименование раздела, фамилию имя, отчество (при его наличии) члена экспертных групп;
> 3) результатов проведенной комплексной вневедомственной экспертизы проекта строительства с указанием: выводов и основных технико-экономических показателей (ТЭП), включающих указанный уровень ответственности и параметры (расстояние, класс опасности) предварительной (расчетной) санитарно-защитной зоны (СЗЗ).
> В случае выдачи положительного экспертного заключения приводится QR-код с ссылкой на окончательную версию проекта строительства.

From 1 Jul 2028 (п. 5), п. 6 subparagraph 2 reads:

> "2) об оценке принятых проектных решений, содержащей: наименование раздела, фамилию имя, отчество (при его наличии) члена экспертной комиссии (экспертных групп), с указанием номера сертификата (при наличии), сведения о соответствии (несоответствии) раздела условиям исходных материалов и разрешительных документов для проектирования, предусмотренных законодательством Республики Казахстан, а также о соблюдении в проектных решениях и расчетах требований градостроительных и технических регламентов, норм и положений государственных и межгосударственных нормативных документов;"

Negative conclusion (п. 10):

> В отрицательном экспертном заключении указываются выявленные нарушения со ссылками на соответствующие нормативно-правовые акты Республики Казахстан, требования градостроительных и технических регламентов, нормы и положения государственных и межгосударственных нормативных документов.

Order 225 has no appendix form. The layout is set by the Portal ("одного окна", п. 3).

## G7 mapping (Axiom's pre-check, not an expert conclusion)

Axiom drafts the conclusion as a pre-check. It does not issue conclusions: only a state or accredited expert organisation does, with the experts' ЭЦП (п. 7–8).

| Order 225 | Axiom output | Source in Axiom |
|---|---|---|
| п. 6.1 basic data | Project name, customer, designer organisation, source materials found in the model | G1 passport: IfcProject, IfcActor/IfcOrganization, IfcDocumentReference, approvals |
| п. 6.2 per section | One block per section (АР, КЖ/КР, ОВ, ВК, ЭО, ПБ …) with conformity/non-conformity to the ИТЗ and norms (the 2028 wording) | G3 ИТЗ results, G6 norm checks, existing rule packs, clash results |
| п. 6.3 conclusions + ТЭП | Overall verdict, plus the ТЭП table: declared vs measured, with the responsibility level and the СЗЗ if declared | G2/G2b ТЭП. Responsibility level and СЗЗ are `needs_input` unless the model declares them |
| п. 10 violations with references | Each remark gives document, edition, clause, element GlobalIds, evidence and the fix | G5 register citations, findings |
