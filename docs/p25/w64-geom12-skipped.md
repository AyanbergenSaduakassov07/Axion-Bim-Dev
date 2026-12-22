# Wave 12 declared-scope checks and deferred clauses

Wave 12 adds 16 advisory checks (12 in `geometry12.py`, 4 in `properties12.py`). Every limit is quoted from the
register text. Scope flags and inputs live in `Axiom_KzNorm` (lengths as IFC length measures; areas, percent,
counts, minutes and angles as plain numbers). An absent scope flag leaves the element unevaluated; a confirmed
failure wins over missing data.

| Clause | Scope flag (class) | Inputs |
| --- | --- | --- |
| СП РК 3.02-113-2014 4.3.1.10 | `HealthcareFireRoads` (IfcBuilding) | `RoadsOnBothLongSides` true; `FireRoadMinDistance` ≥ 5; `FireRoadMaxDistance` ≤ 8 |
| СП РК 3.02-113-2014 4.3.1.25 | `SitePath3To6Percent` (IfcBuilding) | `LevelSectionLength` ≥ 6; `LevelSectionInterval` ≤ 100 |
| СП РК 3.02-110-2012 4.2.3 | `SpecialCorrectionalSite` (IfcBuilding) | `SiteAreaHectares` ≥ 2,2 |
| СП РК 3.06-101-2012 4.3.1.11 | `SitePedestrianPath` (IfcBuilding) | `PathLevelDifference`; above 0,02 м requires `HasPathRamp` true |
| СП РК 3.02-101-2012 4.2.25 | `ResidentialStoreyExits` (IfcBuildingStorey) | `ApartmentAreaOnStorey` above 500 requires `EvacuationExitCount` ≥ 2 |
| СП РК 3.02-101-2012 4.2.26 | `GalleryCorridorStorey` (IfcBuildingStorey) | `BuildingStoreyCount` ≤ 9; `ApartmentAreaOnStorey` ≥ 500 requires `Type1StairExitCount` ≥ 2, otherwise ≥ 1 |
| СП РК 3.02-101-2012 4.4.4.24 | `SlopedCeilingRoom` (IfcSpace) | `CeilingSlopeAngle`; `MinUsableHeight` ≥ 1,6 (30° to below 45°) or ≥ 1,9 (45° and more); `AreaBelow2_5mPercent` ≤ 50 |
| СП РК 3.02-101-2012 4.2.22 | `EgressExitDoor` (IfcDoor) | `OpensInEgressDirection`; exemptions `SanitaryRoom`, `OpensToType3StairLanding`, `FireClassF13`, `SimultaneousOccupants` ≤ 15, `StorageRoomArea` ≤ 200 |
| СП РК 3.02-110-2012 4.4.4.19 | `PreschoolMainRoom` (IfcSpace) | `DaylightNonUniformity` ≤ 5 (as n : 1); when `GroupRoom` is true, `OpenableWindowPercent` ≥ 50 |
| СП РК 3.06-101-2012 4.3.2.23 | `AccessibleRamp` (IfcRamp) | `StructureNonCombustible` true; `StructureREIMinutes` ≥ 60; `EnclosureRMinutes` ≥ 120 |
| СН РК 3.02-07-2014 5.3.2.5 | `SharedBelowAboveStairwell` (IfcSpace) | `SeparateBelowGradeExit` true; `SeparationHeightStoreys` ≥ 1; `SolidFirePartitionType1` true |
| СН РК 3.02-07-2014 5.4.3.9 | `StairwellSmokeScope` (IfcSpace) | `BuildingHeight` ≥ 28 requires `SmokeFree` true; a smoke-free stairwell needs `EntranceViaLiftHall` false and `InInternalCornerOfWall` false |
| СН РК 2.02-01-2023 5.3.17 | `BasementStair` (IfcStair) | `DischargesToType2LinkedVestibule` false |
| СН РК 2.02-01-2023 5.3.19 | `Type3Stair` (IfcStair) | `LandingAtExitLevels` true |
| СН РК 2.02-01-2023 5.3.32 | `StairwellL1` (IfcSpace) | `GlazedOpeningEveryStorey` true |
| СН РК 2.02-01-2023 5.3.33 | `StairwellL2` (IfcSpace) | `RoofGlazingWithFlightGap` or `FullHeightLightShaft` true |

## Limits of a pass

- 4.2.25 and 4.2.26: the area is declared per storey (per section for sectional buildings). The emergency-exit
  rule for dwellings above 15 м (4.2.25) and the end-of-corridor type-3 stair provisions (4.2.26) are not checked.
- 4.4.4.24: below 30° the quote defines no usable height, so only the 50 % share is checked.
- 4.2.22: an exemption counts only when declared; an undeclared exemption does not apply.
- 4.4.4.19: only the 5 : 1 ratio and the 50 % openable share are checked; the daylight calculation is not derived.
- 4.3.2.23: the enclosure rating is a declared value on the ramp, not read from walls.
- 5.4.3.9: the fan, shaft and valve sizing sentence is a calculation and is not checked.
- 5.3.2.5, 5.3.17, 5.3.19, 5.3.32, 5.3.33: declared conditions; Axiom does not trace discharge, landings or glazing.
- 4.3.1.10, 4.3.1.25, 4.3.1.11, 4.2.3 are site-level: each is evaluated once per `IfcSite` (buildings without a
  site count as one group), on one representative building (use matches the rule, then declares the flag, then
  lowest id). The `Axiom_KzNorm` flag and values are read from the `IfcSite` when it declares the flag, otherwise
  from that building. The finding is attached to the representative building.

## Not done

| Clause | Reason |
| --- | --- |
| СП РК 3.02-113-2014 4.2.7 | «размером 1,2 м × 0,9 м» gives an exact size, not a minimum or tolerance, and the count rounding for "один на 200 м²" is not stated. |
| СП РК 3.02-113-2014 4.3.2.27 | List of rooms is a prohibition without a numeric limit; the excepted storage rooms need a room-type mapping. |
| СП РК 3.02-107-2014 Прил. Б Б.1–Б.10, СП РК 3.02-101-2012 Прил. А А.1–А.8 | Area and volume calculation methods. They define how to measure, not a limit to check. |
| СП РК 3.02-107-2014 Б.3 (niche 1 м × 1,8 м) | Inside a measuring method; needs niche polygons the register does not map. |
| СН РК 2.02-01-2023 5.2.1 | A definition of what counts as an evacuation exit, not a requirement. |
| СН РК 3.02-11-2011 5.4.3.16 | Mixes enclosed stalls with a reference to separate accessible toilets in another norm; no single limit. |
| СП РК 4.02-101-2012 7.10.15 | Sealing «нормируемый предел» depends on the crossed element and listed exceptions. |
| СП РК 1.02-114-2018 7.12 | Software capability, not an IFC element property. |
| СП РК 3.02-107-2014 Прил. Б (Б.2–Б.10 other rows), СП РК 3.02-109-2012 (all rows), СП РК 3.02-101-2012 Прил. Б Таблица Б.1 прим. 3 | Already skipped in `w61-geom11-skipped.md`. |
| СП РК 3.06-101-2012 4.3.2.4, 4.3.2.14, 4.3.2.22, 4.3.2.30, 4.3.4.2, 4.3.5.4 | Reasons stand from `w61-geom11-skipped.md`. |
| СН РК 2.02-01-2023 5.3.21–5.3.24, 5.3.54, СП РК 3.02-107-2014 4.1.9, СП РК 3.02-108-2013 4.1.3, СП РК 3.02-101-2012 4.4.4.30, СП РК 3.02-113-2014 4.3.2.2, 4.3.2.11 | Reasons stand from `w61-geom11-skipped.md`. |
