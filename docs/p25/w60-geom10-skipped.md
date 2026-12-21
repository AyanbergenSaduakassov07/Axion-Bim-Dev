# Wave 10 geometry checks and deferred clauses

Wave 10 adds 21 advisory checks in `src/axiom/rules/kz_norms/geometry10.py`. Scope flags and inputs that
IFC does not carry as quantities are declared in `Axiom_KzNorm` (lengths as IFC length measures, percent,
ratios and counts as plain numbers). An absent scope flag leaves the element unevaluated. Missing data inside
a confirmed scope is `insufficient_data`; a confirmed measured failure wins over missing data.

| Clause | Scope flag (class) | Inputs |
| --- | --- | --- |
| СП РК 3.06-101-2012 4.3.2.28 | `AccessibleOpenStair` (IfcStairFlight) | `ClearWidth` ≥ 1,35; `TreadLength`, `RiserHeight` (exterior 0,4 / 0,12, interior 0,3 / 0,15, decided by `IsExternalStair`); `TreadCrossfallPercent` ≤ 2 |
| СП РК 3.06-101-2012 4.3.2.31 | `AccessibleOpenStair` (IfcStairFlight) | `NumberOfRisers` 3 to 12 (risers stand in for steps) |
| СП РК 3.06-101-2012 4.3.2.42 | `AccessibleEquipmentApproach` (IfcSpace) | `ApproachClearWidth`; `RequiresWheelchairTurn90` picks 1,2 m, otherwise 0,9 m |
| СП РК 3.02-101-2012 4.4.3.16 | `CommonStairFlight` (IfcStairFlight) | `ClearWidth` ≥ 0,9; `Headroom` ≥ 2 |
| СП РК 3.02-107-2014 4.2.2.19 | `StraightFlightLanding` (IfcSlab, LANDING) | `ClearWidth` ≥ 1 |
| СП РК 3.02-107-2014 4.2.2.27 | `ExternalFireLadders` (IfcBuilding) | `MaxFireLadderSpacing` ≤ 150 along the perimeter, main façade excluded |
| СП РК 3.02-110-2012 4.4.4.4 | `PreschoolGuard` (IfcRailing) | `GuardHeight` ≥ 1,2; `VerticalGuardGap` ≤ 0,1 |
| СП РК 3.02-110-2012 4.8.2 | `PreschoolEntranceRamp` (IfcRamp) | `ClearWidth` ≥ 1; `BarrierHeight` ≥ 0,3 |
| СП РК 3.02-113-2014 4.2.9 | `RoofGuard` (IfcRailing) | `GuardHeight`; `BuildingHeight` (below 10 m not applicable); `FlatRoof` picks 0,9 m, otherwise 0,6 m |
| СП РК 3.02-113-2014 4.3.2.10 | `WardRoom` (IfcSpace) | `BedCount` ≤ 4 |
| СП РК 3.02-113-2014 4.3.6.12.15 | `DentalTreatmentRoom` (IfcSpace) | `DentalChairCount`, `UniversalUnitAdditionalChairs`; area from `NetFloorArea` or the space outline |
| СП РК 3.02-113-2014 4.5.6.8 | `WardNightLight` (IfcLightFixture) | `MountingHeight`; `ChildrenOrPsychiatricWard` picks 2,2 m, otherwise 0,3 m |
| СН РК 3.02-37-2013 6.7.6 | `OccupiedRoofRamp` (IfcRamp) | `SlopePercent` ≤ 10 |
| СН РК 3.02-37-2013 6.7.7 | `GreenRoof` (IfcRoof) | `SubstrateThickness` ≥ 0,15 |
| СН РК 3.02-37-2013 7.2 | `InternalDrainageRoof` (IfcRoof) | `HasEmergencyOverflow` true; `OverflowThreshold` ≤ 0,15 |
| СП РК 3.02-137-2013 9.4 | `InternalRoofDrain` (IfcWasteTerminal) | `AxisDistanceToParapet` ≥ 0,6; `DepressionDepth` 0,015 to 0,02; `DepressionRadius` ≥ 0,5 |
| СП РК 4.01-101-2012 4.1.6 | `PipeRunRequiresSlope` (IfcPipeSegment) | `PipeSlope` (ratio) ≥ 0,002 |
| СП РК 4.02-101-2012 7.10.17 | `LightGasExhaustDuct` (IfcDuctSegment) | `DuctRise` (ratio) ≥ 0,005 |
| СП РК 2.02-102-2022 4.42 | `FireAutomationUnit` (IfcController) | `MountingHeight`; `InServiceAccessZone` picks 2,2 m, otherwise 1,5 m |
| СП РК 2.02-102-2022 4.43 | `BelowCombustibleCeiling` (IfcController) | `ClearanceToCeiling` ≥ 1 |
| СП РК 2.02-102-2022 4.44 | `HasAdjacentFireAutomationUnit` (IfcController) | `AdjacentArrangement` (vertical 0,05 / horizontal 0,2), `AdjacentUnitSpacing` |

## Limits of a pass

- 4.3.2.31 counts `NumberOfRisers`; the quote counts steps.
- 4.4.4.4 checks height and bar gap only; the adult and child handrail heights are cut off in the register quote and are not checked.
- 4.8.2 does not check the ramp slope: the register quote reads "6 мм", which is not a slope.
- 4.2.9 reads the roof type and building height from declarations on the railing.
- 4.42 sets the 2,2 m and 1,5 m limits from `InServiceAccessZone`; the quote does not say how a dedicated room differs.
- 9.4 treats the 0,5 m radius as a minimum.

## Not done

| Clause | Reason |
| --- | --- |
| СП РК 3.02-109-2012 4.4.1.9, 4.4.3.14 | The document applies to `multifunctional` buildings only, and the norms engine cannot resolve that use from a model. A rule would never run. |
| СП РК 3.02-101-2012 Прил. Б Таблица Б.1 прим. 3 | Needs lift load capacity and cabin axes; the clause id is a table note that the rule id scheme does not slug. |
| СП РК 3.06-101-2012 4.3.2.4, 4.3.2.14, 4.3.2.22, 4.3.2.30 | Already measured by `kz_mgn` (door width, ramp width, ramp slope) as an opt-in МГН pack. A second rule would duplicate it. |


The remaining pending register rows were not triaged individually in this wave; the w57 and w58 skipped lists still apply to them.
