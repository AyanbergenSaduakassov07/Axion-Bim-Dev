# Kazakhstan norm coverage register

W48 G5 records **300 clause rows across 40 document entries**. 27 source extracts contribute requirements, including all eight residential and ten public-building ТЭП annex clauses. The [YAML register](../../standards/kz/norm-register.yaml) records the Russian excerpts, 1-based local source lines, edition metadata, draft IFC mappings and reading gaps.

The review sequence follows the supplied Order 114 scope, starting with schools for 600+ pupils, healthcare, residential buildings of 6+ floors and public buildings of 3+ floors, followed by preschool. The administrative and multifunctional profiles refine the public-building review. These scope cutoffs select projects for review. Each clause still has its own applicability, trigger, exception and required evidence.

Each document status refers to the intended July 2024 ЕГФНТД catalogue snapshot. The local material includes official PDFs and text extracts but no copy of that list. `unverified` means the snapshot status remains open. The 2019 multifunctional СН is `superseded` on evidence from the 2023 successor's preface. The school СП is `source_unavailable` based on the supplied 404. The cover of СП РК 1.02-123-2025 places it `post_snapshot`. Some 2024–2026 printings incorporate later amendments or editorial letters, recorded per document. Use the title-page designation even when the file name differs.

## Coverage

| Document entries | Clause rows | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40 | 300 | 186 | 51 | 62 | 1 | 191 |

The per-document Implemented columns below date from the first wave (35 in total) and are not kept in step. The YAML register and `scripts/coverage_stats.py` are authoritative.

For each profile, add the documents in **Shared checks** to its table. Counts in the profile tables are scoped to that object type. Shared requirements and generic public-building clauses can occur in several profiles, so count each register row once for the overall total. **Total** counts source rows, with continuations kept under the originating clause.

Geometry and property rows are candidates for G6. The models will need the room, route and system classifications listed in the mappings. `needs_input` records the missing project inputs, and `not_model` records a process requirement. The register is draft under [G-10](credibility-plan.md#12-standards-content).

## Clause basis

Every implemented clause carries `basis: derived | declared` in the YAML register. `scripts/coverage_stats.py` reports both counts (`derived_clauses`, `declared_clauses`) beside `implemented_clauses`; README and pilot docs quote them.

- `declared`: pass/fail depends on a value or flag the user declares in the `Axiom_KzNorm` property set (a declared quantity, a declared scope flag such as `_scoped`, or a declared condition). Reading a standard property first and falling back to `Axiom_KzNorm` also counts as declared.
- `derived`: the verdict uses only model geometry, topology, names or standard IFC properties (`Pset_*`, `Qto_*`, IFC attributes), and no code path of the rule reads `Axiom_KzNorm`.

Rule used: starting from each rule's check function, follow every function it calls inside `axiom.rules.kz_norms` (including `functools.partial` arguments and closures). If any reached function uses `declared_bool`, `declared_length`, `INPUTS` or the `Axiom_KzNorm` string, the clause is `declared`; otherwise `derived`. Building-use resolution is applicability, not evidence, and is ignored. Doubt resolves to `declared`. Set `basis` by hand when adding a rule and keep it consistent with this rule.

### Schools (600+ pupils)

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 3.02-11-2011 | 19 | 6 | 6 | 7 | 0 | 0 |
| СП РК 3.02-111-2012 | 0 | 0 | 0 | 0 | 0 | 0 |
| СН РК 3.02-07-2014 | 3 | 1 | 2 | 0 | 0 | 0 |
| СП РК 3.02-107-2014 | 39 | 29 | 0 | 10 | 0 | 9 |

### Healthcare

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 3.02-13-2014 | 5 | 2 | 2 | 1 | 0 | 0 |
| СП РК 3.02-113-2014 | 26 | 22 | 0 | 4 | 0 | 4 |
| СН РК 3.02-07-2014 | 3 | 1 | 2 | 0 | 0 | 0 |
| СП РК 3.02-107-2014 | 35 | 28 | 0 | 7 | 0 | 8 |

### Residential (6+ floors)

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 3.02-01-2023 | 2 | 1 | 0 | 1 | 0 | 0 |
| СП РК 3.02-101-2012 | 40 | 36 | 2 | 2 | 0 | 10 |

### Public buildings (3+ floors)

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 3.02-07-2014 | 3 | 1 | 2 | 0 | 0 | 0 |
| СП РК 3.02-107-2014 | 34 | 28 | 0 | 6 | 0 | 8 |

### Preschool

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 3.02-07-2014 | 3 | 1 | 2 | 0 | 0 | 0 |
| СП РК 3.02-107-2014 | 36 | 30 | 0 | 6 | 0 | 7 |
| СН РК 3.02-10-2011 | 1 | 1 | 0 | 0 | 0 | 0 |
| СП РК 3.02-110-2012 | 24 | 12 | 6 | 6 | 0 | 9 |

### Administrative and domestic buildings

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 3.02-07-2014 | 3 | 1 | 2 | 0 | 0 | 0 |
| СП РК 3.02-107-2014 | 34 | 28 | 0 | 6 | 0 | 8 |
| СН РК 3.02-08-2013 | 3 | 2 | 0 | 1 | 0 | 0 |
| СП РК 3.02-108-2013 | 7 | 5 | 0 | 2 | 0 | 0 |

### Multifunctional buildings

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 3.02-07-2014 | 3 | 1 | 2 | 0 | 0 | 0 |
| СП РК 3.02-107-2014 | 34 | 28 | 0 | 6 | 0 | 0 |
| СН РК 3.02-09-2019 | 0 | 0 | 0 | 0 | 0 | 0 |
| СН РК 3.02-09-2023 | 2 | 1 | 0 | 1 | 0 | 0 |
| СП РК 3.02-109-2012 | 6 | 3 | 2 | 1 | 0 | 0 |

### Shared checks

| Document | Total | `ifc_geometry` | `ifc_property` | `needs_input` | `not_model` | Implemented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| СН РК 2.02-01-2023 | 64 | 29 | 26 | 9 | 0 | 1 |
| СП РК 2.02-102-2022 | 5 | 4 | 0 | 1 | 0 | 0 |
| СП РК 3.06-101-2012 | 26 | 24 | 1 | 1 | 0 | 2 |
| СН РК 2.04-01-2011 | 3 | 1 | 0 | 2 | 0 | 0 |
| СП РК 2.04-104-2012 | 3 | 0 | 0 | 3 | 0 | 0 |
| СН РК 2.04-07-2022 | 1 | 0 | 0 | 1 | 0 | 0 |
| СП РК 2.04-107-2022 | 3 | 0 | 1 | 2 | 0 | 0 |
| СП РК 2.04-01-2017 | 1 | 0 | 0 | 1 | 0 | 0 |
| СН РК 3.02-37-2013 | 4 | 3 | 0 | 1 | 0 | 0 |
| СП РК 3.02-137-2013 | 1 | 1 | 0 | 0 | 0 | 0 |
| СП РК 4.01-101-2012 | 3 | 1 | 1 | 1 | 0 | 0 |
| СП РК 4.02-101-2012 | 3 | 1 | 1 | 1 | 0 | 0 |
| СП РК 1.02-111-2017 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-112-2018 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-113-2018 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-114-2018 | 2 | 0 | 1 | 1 | 0 | 0 |
| СП РК 1.02-115-2018 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-116-2018 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-117-2018 | 2 | 0 | 0 | 1 | 1 | 0 |
| СП РК 1.02-118-2019 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-119-2019 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-120-2019 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-121-2019 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-122-2020 | 0 | 0 | 0 | 0 | 0 | 0 |
| СП РК 1.02-123-2025 | 0 | 0 | 0 | 0 | 0 | 0 |

The BIM entries include existing references to the [KZ delivery pack](../../standards/kz/sources.yaml) and [СП РК 1.02-117 mapping](kz-sp-rk-1.02-117.md). Inventory-only entries have zero clause rows. The title of СП РК 1.02-122-2020 concerns horizontal directional drilling, so it is included as inventory.

## Top 30 review checks

Ranked for a Gosexpertiza-style review, with checks on egress, fire and accessible movement first. This is a review queue. Each limit applies within the named clause's conditions and exceptions.

| Rank | Review check | Source | Evidence to review |
| ---: | --- | --- | --- |
| 1 | Independent exits from healthcare storeys | СП РК 3.02-113-2014 4.2.10 | Trace two exits per floor and verify the fire class, height, area, occupancy and door type for the single-exit exception. |
| 2 | Residential floor and section exit count | СП РК 3.02-101-2012 4.2.25 | Compare apartment area to 500 м²; identify emergency exits in the stated one-exit case above 15 м. |
| 3 | Dispersed exits from preschool group units, verandas, terraces and occupied roofs | СП РК 3.02-107-2014 4.2.2.1 | Trace at least two dispersed exits per applicable space or roof. |
| 4 | Public building escape distance | СП РК 3.02-107-2014 4.2.2.30–4.2.2.31, Tables 8–9 | Trace actual routes. Apply fire class, hall volume or corridor topology and the correct object-type column. |
| 5 | School dead-end corridor exception | СП РК 3.02-107-2014 4.2.2.32 | Check occupancy ≤ 125 чел. and route to the far stair ≤ 100 м for the eligible buildings. |
| 6 | Residential corridor escape and compartmentation | СП РК 3.02-101-2012 4.2.32 | Measure the 40 м and 80 м route limits and the 30 м separation of self-closing partitions. |
| 7 | Unsafe egress door types and hardware | СН РК 2.02-01-2023 5.2.2, 5.3.45, 5.3.50 | Verify operation types, free manual release and antipanic hardware where required. |
| 8 | Escape-door swing | СН РК 2.02-01-2023 5.3.44 | Compare door swing to route direction with the listed use, occupant and room-area exceptions. |
| 9 | Classroom exit door width | СП РК 3.02-107-2014 4.2.2.29 | Clear width ≥ 0,9 м with more than 15 pupils in the room. |
| 10 | Preschool group-unit exit door width | СП РК 3.02-110-2012 4.3.5 | Clear width ≥ 0,9 м, or ≥ 1,2 м where more than 15 people evacuate. |
| 11 | Clinical door openings and door leaves | СП РК 3.02-113-2014 Table 3 | Measure the clear opening against the room row and verify the required leaf arrangement. |
| 12 | Hospital egress corridor width | СП РК 3.02-113-2014 Table 2 | Check minimum widths by room/department group, including 2,4 м in wards. |
| 13 | Preschool egress corridor width | СП РК 3.02-110-2012 4.3.6 | Measure ≥ 1,4 м or ≥ 1,6 м in the stated wheelchair zones. |
| 14 | Residential corridor/gallery clear width and egress headroom | СП РК 3.02-101-2012 4.2.20–4.2.21 | Include sprinkler obstructions in the 2 м headroom check and select width by route type and length. |
| 15 | Public stair clear width and landing width | СП РК 3.02-107-2014 4.2.2.18–4.2.2.20 | Compare the flight with the most populated floor's exit and the applicable minima. |
| 16 | Residential stair width and slope | СП РК 3.02-101-2012 Table 6 | Measure clear width between guards or wall and guard. Compare the slope for each stair type. |
| 17 | Regular egress treads and risers | СН РК 2.02-01-2023 5.3.7–5.3.9 | Identify spirals and inconsistent going or rise within flights and stairwells. |
| 18 | Smoke-free stairwell type | СН РК 2.02-01-2023 5.3.22 and СП РК 3.02-101-2012 4.2.27 | Check the height or storey trigger and the declared stairwell type with applicable exceptions. |
| 19 | Outdoor stair discharge and shared lobbies | СН РК 2.02-01-2023 5.3.31, 5.3.37, 5.3.42–5.3.43 | Trace exterior connections, including minimum independent exterior discharge from shared lobbies. |
| 20 | Fire barriers in ward corridors | СП РК 3.02-113-2014 4.2.14 | Verify type 2 partitions no more than 42 м apart. |
| 21 | Fire-compartment doors | СН РК 2.02-01-2023 5.3.49 | Verify fire rating, self-closing, seals, latch/lock specification and opening direction. |
| 22 | School workshops' supplementary exits | СН РК 3.02-11-2011 5.3.10 | Trace the direct exterior or dedicated corridor route and confirm the classroom separation. |
| 23 | Fire detector provision | СП РК 2.02-102-2022 4.45–4.46 | Count at least two in each protected space or obtain the full one-detector justification. |
| 24 | Wheelchair ramp slope and width | СП РК 3.06-101-2012 4.3.2.22, 4.3.2.30 | Check 1,2 м clear width and documented geometry for the default and constrained cases. |
| 25 | Accessible opening and threshold | СП РК 3.06-101-2012 4.3.2.4–4.3.2.5 | Check entrance clear width ≥ 0,9 м and threshold ≤ 0,014 м where applicable. |
| 26 | Accessible public corridor clearance | СП РК 3.06-101-2012 4.3.2.38 | Check 1,5 м or 1,8 м for two wheelchairs. |
| 27 | Accessible lift cabin and served storeys | СП РК 3.06-101-2012 4.3.4.1–4.3.4.2 | Check cabin dimensions and entry levels. Verify the door-opening recommendation for the relevant project. |
| 28 | Preschool room and hall height | СП РК 3.02-110-2012 4.1.4 | Check ≥ 3 м for regular rooms and ≥ 6 м for the specified halls. |
| 29 | Window-to-floor proportion and daylight | СП РК 3.02-101-2012 4.4.4.15, СП РК 3.02-110-2012 4.4.4.18, СН РК 2.04-01-2011 5.2.5 | Check the geometric ratios by room and opening type. Obtain the КЕО calculation at the relevant design point. |
| 30 | Thermal envelope design | СН РК 2.04-07-2022 5.3 and СП РК 2.04-107-2022 6.1.1–6.1.2 | Review effective resistance, building-specific thermal performance and inner surface temperatures using local climate inputs. |

## ТЭП sources for G2

G2 now has source text for the two calculation annexes. Each mandatory annex clause has its own `ifc_geometry` row and proposed IFC measurement method. For registered areas and volumes, compare declared quantities to the method after computing the model geometry and checking the exclusions. Record a missing input where a model omits a required contour, use, level, datum or terrain.

| Metric | Residential · СП РК 3.02-101-2012 Прил. А | Public · СП РК 3.02-107-2014 Прил. Б |
| --- | --- | --- |
| Room/open-space area | А.1 uses finished floor boundaries without skirting. А.2 uses the interior balcony/loggia/terrace/bay contour excluding the railing. А.3 sends public-use areas to their applicable rules. | Б.5 measures between finished surfaces and includes mansard areas at clear height ≥ 1,6 м. |
| Building and dwelling areas | А.7 sums useful dwelling, non-residential and common property areas and treats occupied roof area as terraces. А.8 applies the balcony/terrace 0,3, loggia 0,5, veranda 0,8 and combined loggia/balcony 0,4 coefficients, with stair, heating appliance and mansard provisions. | Б.1 sums inside the enclosure with multistorey spaces counted once. Б.2 excludes open stairs, shafts and ramps from useful area. Б.3 sets calculated-area exclusions and qualifying corridor/niche cases. Б.4 excludes the listed low technical and exterior spaces. Б.10 defines the retail-area sum. |
| Footprint | А.4 sections the outer contour at plinth level with projections, under-building areas and through-passages. | Б.7 uses the outer contour at plinth level including projecting parts and under-building areas and passages. |
| Construction volume | А.6 sums the geometrically enclosed above- and below-zero volumes with listed inclusions and exclusions. | Б.6 uses the two enclosed volumes relative to ±0.00, including enclosing structures and roof features and excluding the listed details and open areas. |
| Storeys and building height | А.5 includes qualifying plinth storeys when the ceiling is ≥ 2 м above mean designed grade, counts parts separately on sloping sites and omits the top technical floor for lift sizing. §3.1.1 defines general and egress height. | Б.8 includes eligible above-ground technical levels and the qualifying plinth, with a separate exclusion for the uppermost technical storey. Б.9 refers height to СП РК 3.02-101. |

## Gaps and G-10 review questions

- **School source.** СП РК 3.02-111-2012 is recorded as `source_unavailable`. The school profile therefore includes its building norm and the applicable shared/public checks. Obtain the official СП for school-specific classroom area, room height and quantitative circulation coverage.
- **Catalogue and editions.** Reconcile each designation and applicable edition with the archived July 2024 list and with the date the particular project is assessed. The file named `СН_РК_3.02-09-2019` contains the 2023 successor. Confirm the newer editions' applicability and the conflicting order numbers in the fire-automation preface and annotations.
- **Preschool and healthcare tables.** Verify the split preschool annex rows and the СП РК 3.02-113 specialty room-area programme (Прил. Ж) from the page layout with the room type, bed/place counts and exceptions. Confirm the printed preschool ramp slope in 4.8.2, which gives «6 мм» for the slope.
- **Egress tables.** PDF pages 127–128 of СП РК 3.02-107 restore the Table 8–10 column layout. The repeated «I, I» in 4.2.2.28, «0,2 м3» for an aisle-area condition in Table 8 and overlapping 25% criteria in Table 10 require confirmation. Agree how to measure real route length and independence, how to assign density and use to each route, and how to evaluate accessible and stretcher paths with door swings and furniture.
- **Residential lifts and compartment limits.** PDF page 153 restores the Annex Б lift-count columns. Confirm the four-lift capacity assignment and all design-brief or calculation exceptions. Read residential fire-compartment Tables 2–3 against their original merged headers before applying fire area/height thresholds.
- **Accessibility and fire IFC data.** Agree designations for space use, exit role, stairwell type, compartment, fire/combustibility class, lift function and door hardware. Verify which IFC quantities are as-built clear dimensions and when the finished geometry must be measured. Resolve how СП РК 3.06-101 slope fractions and the occupancy-specific ramp provisions apply together.
- **Light, thermal and ventilation.** Read the multilevel КЕО/lux columns of СП РК 2.04-104 Table 2 and Annex И, thermal formula (6.1) and the СН РК 2.04-07 Table 4 coefficients at page level. Confirm the СП РК 4.02-101 clause 7.10.16 printed «не менее 100 мм» wording before deriving any duct clearance. Agree which simulation inputs, climate station and glazing/thermal data the specialist will accept.
- **ТЭП evidence.** Agree the grade and zero-datum conventions, envelope closeout around stilts and passages, room use tags, counting of multilevel spaces and the mansard height/angle wording in А.8. Request known-answer calculations for both annexes before G6.
- **Coverage boundary.** G5 is a curated register of the supplied local texts. Detailed tables, specialist room schedules, cross-referenced regulations and some less common geometry and property cases still need source rows and G-10 review. The registered mappings remain advisory pending that review.

The quote test checks the first 60 normalized characters of each of the **340** cited excerpts within ±40 physical lines. The continuation excerpts handle long clauses and page breaks without changing the 600-character limit. Blank space, soft hyphens and the extraction marker U+FFFE are normalized for matching. The source PDFs and extracts remain in the local `data/sprk` corpus.
