# Wave 8 corridor, vestibule and exit checks

Wave 8 adds ten advisory checks for Bucket C. In this register revision, pending
rows omit the `implemented` key. Applicability and geometry that the egress
graph cannot measure come from declared `Axiom_KzNorm` inputs. Declare lengths as
IFC length measures in model units and crossfall as a numeric percentage in
percentage points. Scope flags are booleans. An absent scope flag leaves an
element unevaluated. Missing evidence within a confirmed scope returns
`insufficient_data`, with a confirmed violation taking precedence.

| Clause | Evidence required |
| --- | --- |
| СП РК 3.02-113-2014 4.2.14 | Mark each full ward corridor with `WardCorridor`. Declare `HasType2FirePartitions` and `MaxCorridorSectionLength`, including the sections at the ends. |
| СП РК 3.02-107-2014 4.2.2.56 | For each `Corridor`, declare `CorridorLength`. Set `WardCorridor` only on ward corridors; an absent flag means not a ward corridor, because 4.2.14 owns ward evidence. Use the longest section, including both ends, for `MaxCorridorSectionLength`. For corridors over 60 m, declare `HasSelfClosingSectionDoors`. Ward corridors also require `HasType2FirePartitions`. |
| СП РК 3.02-101-2012 4.2.30 | Mark residential balconies, loggias and galleries that provide an H1 air-zone passage with `H1AirZonePassage`. Declare the minimum clear width, guard height and door-axis spacing as `AirZoneClearWidth`, `AirZoneGuardHeight` and `AirZoneDoorAxisSpacing`. Record glazing with `AirZoneHasGlazing`. The glazing ban covers balconies and loggias only, so set `AirZoneIsGallery` on galleries to skip it and whether the served enclosure has any non-heating equipment with `StairwellHasOnlyHeatingEquipment`. |
| СП РК 3.02-101-2012 4.2.32 | Mark each `ResidentialCorridorGallery`. Declare `MaxApartmentToStairLiftDistance` and `MaxStairLiftSpacing`, which always apply. The 30 m partition checks (`MaxCorridorSectionLength` including both ends, `HasSelfClosingSectionDoors`) apply only to corridors longer than 30 m, so declare `CorridorLength`; set `IsGallery` to skip them for galleries. Use distances along the designed route. |
| СП РК 3.02-101-2012 4.6.11 | Mark each applicable stairwell exit opening with `AccessibleStairwellOpening` on its door or unfilled opening. Provide the usable `ClearWidth`. |
| СП РК 3.02-107-2014 4.1.12 | Use `ThroughPassageCase = vehicle` on a drive-through space with its minimum `ThroughClearWidth` and `ThroughClearHeight`. Use `stairwell_pair` on a space representing a pair of successive stairwell through-passages and give `StairwellThroughPassageSpacing`. |
| СП РК 3.02-107-2014 4.2.2.63 | On the space representing the relevant stair door pair, set `SmokeFreeStairDoorPair` and declare `FireDesignBuildingHeight` and `StairDoorAxisSpacing`. |
| СП РК 3.06-101-2012 4.3.2.2 | Set `AccessibleEntranceSurface` to `ramped_landing`, `entrance_landing` or `vestibule`. Declare `EntranceCrossfallPercent` for each and `EntranceClearWidth` and `EntranceClearDepth` for ramped entrance landings. |
| СП РК 3.06-101-2012 4.3.2.39 | Mark a `FurnishedAccessiblePassage` and declare its narrowest `FurnishedPassageClearWidth` after equipment and furniture are in place. |
| СП РК 3.02-107-2014 4.2.2.1 | Mark each preschool group unit, walking veranda, open terrace and occupied roof with `PreschoolDispersedExits`. The space graph counts routes to the exterior with no shared passage or intermediate space. Declare `ExitsAreDispersed` for the qualifying exits using project evidence. The quote gives no numeric spacing criterion. The check fails only when the space has fewer than two distinct passages leading outside or to a space that reaches outside without it. Two passages into one corridor are two exits: with fewer than two disjoint routes they give insufficient data on `ExitsAreDispersed`, never a failure. A count below two with unresolved links is insufficient data. |

A pass covers the tagged entities and the supplied evidence. The evaluator
depends on the model author for a complete inventory, including a representative
space for each preschool group unit or occupied roof and declarations for each
relevant pair of passages or doors.

## Clauses deferred from Wave 8

| Register clauses | Reason |
| --- | --- |
| СП РК 3.02-107-2014 4.2.1.55 and СН РК 2.02-01-2023 5.3.42–5.3.43 | Wave 7 owns counts for stages and shared discharge lobbies. |
| СН РК 2.02-01-2023 5.3.31, 5.3.37, 5.3.55 | Wave 7 owns lobby discharge, smoke-free stair discharge and atrium routing. The atrium quote restricts routing and gives no dimensional limit. |
| СН РК 3.02-11-2011 5.3.10, 5.4.3.12, 5.4.3.14 and СН РК 3.02-13-2014 5.3.7 | Workshop and gym routes, heated school vestibules, and basement pressurization and door exceptions need classified route or construction evidence. The vestibule quotes provide no dimensional limit. |
| СП РК 3.02-113-2014 4.2.10, 4.3.2.13 | Compartment-level exit inventories with use and occupancy exceptions, and daylight openings in ward corridors, require other evidence. |
| СП РК 3.02-101-2012 4.1.6, 4.2.13, 4.2.25–4.2.27 | Need inner-perimeter drive spacing, continuous rated enclosure geometry, or apartment grouping and counts by floor or section. Exit exceptions also rely on referenced provisions. |
| СП РК 3.02-101-2012 4.4.3.3, 4.4.3.7, 4.4.3.16, 4.4.4.30 | Stair glazing and openings need per-storey enclosure evidence. Flight width and headroom, and the dwelling-specific geometry, are outside this route section slice. |
| СН РК 3.02-07-2014 5.4.3.9 and СН РК 2.02-01-2023 5.3.21–5.3.24, 5.3.28–5.3.30, 5.3.32–5.3.36, 5.3.39 | Need building-wide stair classification, fire design inputs, façade and enclosure geometry, or equipment inventories. |
| СП РК 3.02-107-2014 4.2.2.31 and СП РК 3.02-108-2013 4.2.9 | Travel limits require route distances and occupancy/fire classification. Administrative exit and flight widths depend on workforce applicability. |
| СП РК 3.02-110-2012 4.3.4, 4.4.1.17 | Protected sections need classified partitions and door hardware. Preschool airlock width and depth are already implemented. |
| СН РК 2.02-01-2023 5.2.4, 5.2.8, 5.3.11–5.3.13, 5.3.17 | Exit dispersal requires a source-backed criterion or project evidence. Obstructions, concealed openings, continuous partitions and basement discharge need complete element, route and construction inventories. |
| СП РК 3.06-101-2012 4.3.2.4, 4.3.2.42, 4.3.5.4 | Sports-facility widths depend on the wheelchair envelope. Equipment approaches and turns require local clearance geometry. The recommended vestibule-related apartment area increase needs a comparison baseline. |

See the Wave 7 skipped list and the full-coverage plan for other route-tracing
clauses and clauses in the other buckets.

## Known limits

- 4.2.30 and the stairwell discharge checks read stairwell properties declared on the space. Heating-only equipment in the stairwell (`StairwellHasOnlyHeatingEquipment`) is a declaration, not a measurement.
- 4.2.2.1 treats an external terrace or roof as a space tagged with `PreschoolDispersedExits`. Exits to an external terrace need an outside boundary or an external space in the graph, otherwise the count is a lower bound.
