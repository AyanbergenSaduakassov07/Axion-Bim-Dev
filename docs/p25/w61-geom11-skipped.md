# Wave 11 geometry checks and deferred clauses

Wave 11 adds 16 advisory checks in `src/axiom/rules/kz_norms/geometry11.py`. Scope flags and inputs that IFC
does not carry as quantities are declared in `Axiom_KzNorm` (lengths as IFC length measures; areas, percent,
ratios as plain numbers). An absent scope flag leaves the element unevaluated. Missing data inside a confirmed
scope is `insufficient_data`; a confirmed failure wins over missing data.

| Clause | Scope flag (class) | Inputs |
| --- | --- | --- |
| СП РК 3.02-113-2014 4.3.2.9 | `DaylitClinicalRoom` (IfcSpace) | `RoomDepth`, `RoomWidth` (width / depth ≥ 0,5); `OneSidedDaylight` true makes depth ≤ 6 m binding |
| СП РК 3.02-110-2012 4.4.2.8 | `PreschoolBedroomBeds` (IfcSpace) | `BedRowSpacing` ≥ 0,5; `HeadboardSpacing` ≥ 0,2 |
| СП РК 3.02-101-2012 4.1.6 | `ThroughPassage` (IfcSpace) | `ClearWidth` ≥ 3,5; `ClearHeight` ≥ 4,25; `SpacingAlongInnerContour` ≤ 300 |
| СП РК 3.02-101-2012 4.2.13 | `NonSectionalTechnicalCompartment` (IfcSpace) | `CompartmentArea` ≤ 500 (falls back to the space area) |
| СП РК 3.02-101-2012 4.4.3.3 | `StairL1Window` (IfcWindow) | `OpenableSashArea` ≥ 1,2 |
| СП РК 3.02-101-2012 4.4.3.7 | `StairwellL2` (IfcSpace) | `RoofLightArea` ≥ 4 with `FlightGap` ≥ 0,7, or `ShaftArea` ≥ 2 |
| СП РК 3.02-107-2014 4.1.4 | `RoomBelowNormArea` (IfcSpace) | `AreaReductionPercent`; `BuiltIntoResidential` picks 15 %, otherwise 5 % |
| СП РК 3.02-107-2014 4.2.2.15 | `IndoorPeopleRamp` (IfcRamp) | `SlopeRatio` ≤ 1:6 |
| СП РК 3.02-108-2013 4.2.9 | `MobilityImpairedWorkforceRoute` (IfcDoor, IfcStairFlight) | `ClearWidth` ≥ 0,9 (door) or ≥ 1,2 (flight) |
| СП РК 3.06-101-2012 4.3.5.7 | `DisabledResidentRoom` (IfcSpace) | `RoomWidth` by `MobilityGroup` (disabled 3,0 / limited 3,3 / wheelchair 3,4); `RoomDepth` ≤ 2 × width, ≤ 4,5 when `HasSummerRoom` |
| СН РК 2.02-01-2023 5.3.7 | `EgressStair` (IfcStair) | `PredefinedType` is not `SPIRAL_STAIR` |
| СН РК 2.02-01-2023 5.3.34 | `EgressStair` (IfcStair) | `HasGuard` true |
| СН РК 2.02-01-2023 5.3.36 | `StairwellEnclosure` (IfcSpace) | `ContainsBuiltInRoom` false |
| СН РК 2.02-01-2023 5.3.28 | `StairH1AirZone` (IfcSpace) | `CrossingIsOpen` true |
| СН РК 2.02-01-2023 5.3.29 | `StairH1AirZone` (IfcSpace) | `InInternalCorner` false |
| СН РК 2.02-01-2023 5.3.30 | `StairH1AirZone` (IfcSpace) | `HasGuardrail` true |

## Limits of a pass

- 4.3.2.9 checks the 6 m one-sided cap and the 0,5 ratio only. The 5 / 4,5 / 3,5 m minimums for named
  room types are not checked: the room type has no IFC mapping in the register.
- 4.2.2.15 checks only the indoor 1:6 limit. The register quote ends after that tier, so the other
  limits are not available.
- 4.4.3.3 does not model the three exceptions (no window at the ground-floor exit, H1 glazed doors, L2 roof light).
- 4.2.9 relies on the flag to mark the exit door and the stair-flight on the mobility-impaired route.
- 4.3.5.7 reads width and depth from declarations; an undeclared `MobilityGroup` fails only below 3,0 m and
  is `insufficient_data` between 3,0 and 3,4 m.
- 5.3.28 to 5.3.30 and 5.3.34 to 5.3.36 are declared conditions; Axiom does not derive an air zone or an
  internal corner from geometry.

## Not done

| Clause | Reason |
| --- | --- |
| СП РК 3.02-109-2012 (all rows) | Applies to multifunctional buildings only; the engine cannot resolve that use, so a rule would never run. |
| СП РК 3.02-101-2012 Прил. Б Таблица Б.1 прим. 3 | Table note; the rule-id scheme cannot slug it. |
| СП РК 3.06-101-2012 4.3.2.4, 4.3.2.14, 4.3.2.22, 4.3.2.30 | Duplicate `kz_mgn` (KZ-MGN-001/003); 4.3.2.4 sports-wheelchair case and 4.3.2.30 8 % vs 1:12 are ambiguous. |
| СП РК 3.06-101-2012 4.3.4.2, 4.3.5.4 | Skipped in earlier waves; no new source text. |
| СП РК 3.02-113-2014 4.3.2.1, 4.3.2.2, 4.3.2.11 | 4.3.2.2 exceptions live in 4.3.2.3 (missing); the others lack an unambiguous mapping. |
| СП РК 3.02-101-2012 4.4.4.30 | Earlier skip reason stands. |
| СП РК 3.02-107-2014 4.1.9 | Earlier skip reason stands. |
| СП РК 3.02-108-2013 4.1.3 | Needs the climate subregion IVA and mobile-building status; too many conditions. |
| СН РК 2.02-01-2023 5.2.2, 5.3.21 to 5.3.24, 5.3.54 | Earlier skip reasons stand (5.3.22 mixes the Latin "H1" and Cyrillic "Н1"; no unambiguous height input). |
| СН РК 3.02-13-2014 5.3.7, СН РК 3.02-10-2011 5.3.7 | Property or route rules without a single numeric limit; need a design answer. |
