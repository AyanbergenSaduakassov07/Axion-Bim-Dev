# needs_reading resolution (plan row 15)

The register held 14 `needs_reading` marks: 13 gap records and one clause note (4.2.2.28). Each was read against
`data/sprk/*.txt` and, for tables, the PDF layout (`pdftotext -layout`). No clause became implementable without
inventing norm text, so no rule was added and the implemented count is unchanged. Each gap now has status
`insufficient_data` (with a "Decidable after" note) or `not_a_requirement` (edition metadata); the notes live in
`standards/kz/norm-register.yaml`.

| Clause | Outcome | Reason |
| --- | --- | --- |
| СП РК 3.02-113-2014 Прил. Ж | insufficient_data | Areas depend on visits per shift; IFC has no such capacity. Rows mix areas, counts and sums. |
| СП РК 3.02-101-2012 Прил. Б Таблица Б.1 | insufficient_data | Capacity per lift cannot be assigned (one-lift rows list two options, 4-lift row names two capacities); needs dwelling class and flat area. |
| СП РК 3.02-101-2012 Таблицы 2–3 | insufficient_data | Height-to-area pairing unclear for IIIа to V (3 м heights); no fire degree or compartment in IFC. |
| СП РК 3.02-107-2014 4.2.2.28 | insufficient_data | RU, KZ and PDF all print «I, I»; the intended class is not in the source. |
| СП РК 3.02-107-2014 Таблица 8 поз. 2 | insufficient_data | «0,2 м3» as an area basis; needs hall volume and passage area. |
| СП РК 3.02-107-2014 Таблица 10 поз. 2 | insufficient_data | Rows 1 and 2 overlap at 25% and above with different limits. |
| СП РК 3.02-110-2012 4.8.2 | insufficient_data | Slope printed as «6 мм»; width and barrier height already checked. |
| СП РК 3.02-110-2012 Прил. В и Г | insufficient_data | Presence matrices, not areas; empty cells lost in the extract. |
| СП РК 2.02-102-2022 Предисловие и 4.2 | not_a_requirement | Amendment order id (№67 or №68-НҚ); edition metadata. |
| СП РК 2.04-104-2012 Таблица 2, Прил. И | insufficient_data | Split columns; needs work category and room function. |
| СП РК 2.04-107-2022 6.1.1 (6.1) | insufficient_data | Formula verified (R0норм = R0тр · mр); needs climate inputs and СН РК 2.04-07 table 4. |
| СП РК 3.02-137-2013 Предисловие | not_a_requirement | Amendment order date 2019 against 2024; edition metadata. |
| СП РК 4.02-101-2012 7.10.16 | insufficient_data | «не менее 100 мм» as printed forbids placement at 100 мм or more; intended condition unstated. |
