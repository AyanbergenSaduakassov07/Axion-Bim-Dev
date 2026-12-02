# RU / KK UI string review — 2026-12-02 (P23 T33)

**This is a machine review.** A native Kazakh-speaking construction professional, and a Russian-speaking
expertise reviewer, must still sign off before the UI is shown to the Ministry or Госэкспертиза.

Scope: `apps/web/src/i18n-ru.ts`, `apps/web/src/i18n-kk.ts`. Each entry was compared with its English key
for meaning, placeholders, terminology, script and register. RU terms were checked against the text of
SP RK 1.02-114-2018 (`data/sprk/SP_RK_1.02-114-2018.txt`).

## Counts

| | Entries reviewed | Entries changed | Key parity | Placeholder mismatches |
|---|---|---|---|---|
| RU | 945 | 10 | 945 = 945, none missing | 0 |
| KK | 945 | 45 | 945 = 945, none missing | 0 |

Gates: `npx tsc --noEmit` clean, `npm test` 86/86 pass (includes the i18n key and placeholder tests).

## Glossary (one term per concept)

| English | RU | KK | Note |
|---|---|---|---|
| finding | замечание | ескертпе | KK file header already fixed this; `ескерту` = warning only |
| issue (tracked) | замечание | мәселе | |
| warning | предупреждение | ескерту | |
| revision | ревизия | ревизия | not `нұсқа` (= version) |
| clash | коллизия | коллизия | not `қақтығыс`; SP RK uses коллизия |
| tolerance | допуск | шақтама | standard KZ term for допуск; `рұқсат` = permission |
| clearance | зазор | саңылау | |
| class (IFC) | класс | класс | not `сынып` (school class) |
| draft | черновик | қаралама | `жоба` = project/design, ambiguous |
| site | площадка | алаң | as in құрылыс алаңы |
| object (building) | объект | нысан | |
| concept model | концептуальная модель | тұжырымдамалық модель | |
| deflection | прогиб | майысу | |
| member (frame) | стержень | сырық | |
| severity | критичность | маңыздылық | RU web still mixes in важность, see follow-ups |
| client | заказчик | тапсырыс беруші | |
| stage | стадия | кезең | see uncertain U1 |
| quantity takeoff | ведомость объёмов | көлемдер тізімдемесі | |
| revoke (token) | отозвать | күшін жою | |
| Copilot | ассистент | көмекші | matches README.ru.md |
| SP RK | СП РК | ҚР ЕЖ | |
| IFC, IDS, BCF, GlobalId, MHI, SHA-256 | untranslated | untranslated | |

## Notable changes

| Lang | Key | Before | After | Why |
|---|---|---|---|---|
| KK | {n} findings remain open. (+5 more finding strings, where-rule notes, gate texts) | Ашық ескертулер: {n}. | Ашық ескертпелер: {n}. | `ескерту` means "warning", a separate status in the same UI; findings read as warnings |
| KK | Accepted with comments | Ескертулермен қабылданды | Ескертпелермен қабылданды | same; matches RU «с замечаниями» |
| KK | Enter your name in an issue first | Алдымен ескертуде атыңызды жазыңыз | Алдымен мәселеде атыңызды жазыңыз | issue = мәселе |
| KK | Draft / Save as draft / draft calculation (4) | Жоба нұсқасы; есеп жобаға қайтады | Қаралама; қаралама күйіне қайтады | `жоба` reads as "project/design"; "returns to the project" was wrong |
| KK | Tolerance, mm / Tolerance {mm} mm / 10 mm tolerance / hard clashes (4) | Рұқсат, мм | Шақтама, мм | `рұқсат` = permission; шақтама is the normative term |
| KK | Callout | Ескертпе | Ерекшеленген блок | collided with the finding term in the page editor |
| KK | View clash in 3D / Clash in 3D | Қақтығыс… | Коллизия… | glossary; every other clash string uses коллизия |
| KK | Select a revision / This revision has no IFC analysis models / clash scope text | Нұсқа… | Ревизия… | revision ≠ version |
| KK | Classes A/B, scope text, unsupported classes (4) | сынып | класс | IFC class; rest of file uses класс |
| KK | 3D model viewer… | 3D модель көрсеткіші | 3D модельді қарау құралы | көрсеткіш = indicator/gauge |
| KK | Axis {lo}–100 MHI points. | Ось: … | Шкала: … | Russian word; RU uses шкала |
| KK | Maximum deflection from chord | … иілу | … майысу | deflection elsewhere is майысу |
| KK | Revoke / revoked (3) | Кері қайтару | Күшін жою | "return back" does not mean revoke a token |
| KK | Site coordinates (2) | Учаске координаталары | Алаң координаттары | match the georeferencing string and spelling used elsewhere |
| KK | Against class (* = any) | Қарсы класс | Класспен | "opposing class" was a literal calque |
| KK | Concept model unsupported / Describe the concept | Концептуалды / Концепцияны | Тұжырымдамалық / Тұжырымдаманы | one term with "New concept model" |
| KK | Quantity takeoff | Көлемдер ведомосы | Көлемдер тізімдемесі | calque of ведомость |
| KK | Home / Object type | Басты / Объект түрі | Басты бет / Нысан түрі | incomplete label; Russian loan where KK term exists |
| KK | Copilot dock / Close / Open a project… | Copilot … | Көмекші … | rest of KK file calls it Көмекші |
| RU | Copilot (title) vs body strings | Ассистент / Копилот / Copilot mixed | ассистент everywhere | three names for one feature; README.ru.md uses Ассистент |
| RU | Large model: showing it storey by storey | показываю по этажам | отображение по этажам | first-person, informal |
| RU | {rule}: evidence truncated at {n} violations | доказательства усечены на {n} нарушениях | обоснование сокращено до {n} нарушений | evidence is «обоснование» elsewhere; ungrammatical case |
| RU | Walk forward | вперед | вперёд | file uses ё consistently |

## Follow-ups outside owned files

- `src/axiom/i18n.py` (backend certificate/report strings) duplicates some web strings. Mirror the KK fix there:
  `{n} IFC schema where-rule findings…` should use `ескертпелер`, not `ескертулер`.
- RU severity is «критичность» in labels but «важность» in the gate texts (`{n} open findings at severity…`,
  `Policy: MHI ≥…`, `Reject on open findings from severity`), and level `critical` is the adverb «критично»
  next to «высокая/средняя/низкая». Not changed in the web file because the backend uses the same wording;
  change both together (suggest «критичность», «критическая»).
- RU "delivery" is «выдача» in gate texts and «поставка» in dashboard/stage strings. SP RK 1.02-114 uses
  «поставка информации», so «поставка» is defensible; pick one in web and backend together.

## Uncertain — for a native speaker

| # | Lang | Key | Current | Question |
|---|---|---|---|---|
| U1 | KK | Stage / Select a stage / Delivery stage is unset | Кезең | Kazakh norms may use `саты` (жобалау сатысы) for стадия П/РП/РД |
| U2 | KK | Deliveries accepted/rejected, no delivery, Latest delivery, Delivery decision | жеткізілім / тапсырылым / тапсыру / Қабылдау шешімі | three terms for "delivery"; which is used in ҚР ЕЖ 1.02-114 KK text? |
| U3 | KK | Base (older) vs rule unresolved in base | Негізгі vs базалық | pick one |
| U4 | KK | Bending stress σ = M/W | Июдағы кернеу | vowel harmony: июдегі? or иілу кернеуі |
| U5 | KK | Assumptions | Болжамдар | `болжам` = forecast; `жорамалдар` / `қабылданған шарттар`? |
| U6 | KK | singular stiffness matrix | ерекше | `өзгеше матрица` is the usual math term? |
| U7 | KK | IFC load group … non-finite value | мәні шексіз | non-finite also covers NaN; `мәні жарамсыз`? |
| U8 | KK | {n} of {total} findings | {total} ескертпенің {n} | natural form, e.g. `{total} ескертпенің {n}-і`? |
| U9 | KK | No open issues: nothing failed, warned or errored… | бұл тексеруде өтпеген, ескерту немесе қате жоқ | awkward list; rewrite |
| U10 | KK | reported | есепте | context is a coverage badge; `тіркелді`? |
| U11 | RU/KK | Civil (calculation discipline) | Гражданский / Азаматтық | likely means civil works (генплан, наружные сети), not «гражданский» |
| U12 | KK | persistent | сақталған | `сақталуда` (still present)? |
| U13 | RU | Thinking… | Думаю… | first person; acceptable for chat, or «Обработка…» |
| U14 | KK | Hard clashes | Қатаң коллизиялар | is `қатаң` the accepted KZ BIM term for hard clash? |
| U15 | KK | Team | Команда | Russian loan; `Топ` clashes with Group |
| U16 | KK | Frame load targets | Жүктеме нысандары | `нысан` now means object; `жүктеме түсетін элементтер`? |
