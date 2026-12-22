# Wave 14 declared-scope checks and deferred clauses

Wave 14 adds 10 advisory checks in `src/axiom/rules/kz_norms/geometry14.py`, all `basis: declared`. Each tests
only what the register quote states. An undeclared scope flag leaves the element `not_evaluated`, a false flag is
`not_applicable`, and a missing input in a confirmed scope is `insufficient_data` ("Decidable after" names the
property). A confirmed failure wins over missing data. Axiom does not derive any of these facts from the model.

| Clause | Scope flag (class) | Inputs |
| --- | --- | --- |
| СП РК 3.02-113-2014 4.2.7 | `BasementWindowedStorey` (IfcBuildingStorey) | `BasementArea` (m2), `BasementWindowCount` ≥ area / 200, `BasementWindowSizeAsRequired` (1,2 м × 0,9 м), `BasementWindowWells` true |
| СП РК 3.02-113-2014 4.3.2.1 | `HealthcareStoreyLimits` (IfcBuilding) | `AboveGroundStoreys` ≤ 9; `HasChildrenWards` then `ChildrenWardsHighestStorey` ≤ 5; `HasYoungChildOrPsychiatricWards` then `YoungChildOrPsychiatricWardsHighestStorey` ≤ 2 |
| СП РК 3.02-113-2014 4.3.2.27 | `BasementOrPlinthSpace` (IfcSpace) | `HasProhibitedBasementUse` false |
| СП РК 3.02-107-2014 4.1.9 | `PublicSlopedCeilingRoom` (IfcSpace) | `MeanHeightMeetsMinimum` true, `MinimumHeightAnyPart` ≥ 2,5 |
| СП РК 3.02-108-2013 4.1.3 | `RoomHeightScope` (IfcSpace) | `RoomHeightKind` (`amenity` or `assembly`), `ClearHeight`, `ClimateSubregionIVA`, `MobileBuilding` |
| СН РК 3.02-13-2014 5.3.7 | `ShaftConnectedToBasement` (IfcSpace) | `IsLiftShaftWithPressurizedHalls`, `HallDoorsSelfClosing` true |
| СН РК 3.02-10-2011 5.3.7 | `PreschoolBuiltInOrBlocked` (IfcBuilding) | `HasIndependentOutdoorExits` true, `SchoolTransitRouteThroughPreschool` false |
| СН РК 2.02-01-2023 5.3.24 | `CorridorDividedByFirePartitions` (IfcSpace) | `SmokeFreeStairsToDifferentSections` true |
| СП РК 4.02-101-2012 7.10.15 | `TransitDuctPenetration` (IfcDuctSegment) | `ShaftFloorPassageExempt` true is `not_applicable`; else `SealedWithNoncombustible`, `FireResistanceLimitMaintained` true |
| СП РК 3.02-101-2012 Прил. Б Таблица Б.1 прим. 3 | `LiftRated630Or1000kg` (IfcTransportElement) | `CabinLongSide` ≥ 2,1, `CabinShortSide` ≥ 1,1 |

## Limits of a pass

- 4.2.7: the quote gives an exact window size, so size is a declared boolean, not a measured tolerance. The
  count test is `count × 200 ≥ area`, so no rounding rule is invented.
- 4.3.2.1: the ward gates are required declarations; an open gate is `insufficient_data`.
- 4.3.2.27: the flag is true when the space holds a listed use other than the excepted storerooms.
- 4.1.9: the quote does not give the required mean height by use; `MeanHeightMeetsMinimum` is the declaration
  that it was met under the clause for that room type.
- 4.1.3: the quote lists 2,5 м (2,7 м in subregion IVA) for amenity rooms, 3 м for assembly halls, canteens and
  administrative rooms, and 2,4 м for mobile buildings. Mobile buildings are read as taking 2,4 м for every kind.
  When a flag is open, the check passes if the height meets every possible minimum, fails if it misses all of
  them, and otherwise asks for the flag.
- 5.3.7 (3.02-13): the ban covers lift shafts and stairwells; only a lift shaft with pressurised halls is excepted.
- Б.1 note 3: the quote says "2,1 м x 1,1 м" without naming depth or width, so the long and short side are checked.

## Not done

| Clause | Reason |
| --- | --- |
| СН РК 3.02-13-2014 5.7.6 | Register marks it `coverage: out_of_scope` (street kerb ramps are not building elements). |
| СН РК 3.02-09-2023 5.3.3 | Register marks it `coverage: out_of_scope`; depends on site roads. |
| СП РК 3.02-109-2012 4.3.15, 4.3.26, 4.4.1.9, 4.4.3.3, 4.4.3.14 | Multifunctional buildings only; the engine cannot resolve that use, so a rule would not run. |
| СП РК 3.02-113-2014 4.3.2.2 | Exceptions live in 4.3.2.3, which the register does not hold. |
| СП РК 3.02-113-2014 4.3.2.11, СП РК 3.02-101-2012 4.4.4.30, СН РК 2.02-01-2023 5.2.2, 5.3.44 | The register quote is cut off mid-sentence or mid-list. |
| СН РК 2.02-01-2023 5.2.1, 5.2.4, 5.3.10 | A definition, a criterion-free «рассредоточено», and hazard tables not in the register. |
| СН РК 3.02-11-2011 5.3.14, 5.4.2.2, 5.4.3.15, 5.4.3.16 | Referral to an external regulation, a room-composition statement, no distance, and mixed requirements. |
| СП РК 3.06-101-2012 4.3.2.4, 4.3.2.14, 4.3.2.22, 4.3.2.30 | Already measured by `kz_mgn`; a second rule would duplicate it. |
| СП РК 3.06-101-2012 4.3.4.2, 4.3.5.4 | Recommendations tied to a design brief or a baseline area absent from the model. |
| СН РК 2.04-01-2011 5.2.1, СП РК 2.04-107-2022 5.1.4 | «как правило» with exceptions elsewhere; a preference list with no limit. |
| СП РК 1.02-114-2018 7.12 | Software capability, not a model property. |
| Area, volume, height and storey-count methods (3.02-101 3.1.1, Прил. А; 3.02-107 Прил. Б Б.1 to Б.10; 3.02-08 5.1.6, 5.1.7) | Measuring methods, not limits. |

## Known limits

- СН РК 3.02-10-2011 5.3.7 (ODVO) runs only when the building use is preschool. An ODVO built into a residential or
  multifunctional building is not evaluated.
- `ShaftFloorPassageExempt` true on СП РК 4.02-101-2012 7.10.15 gives `not_applicable`: shaft floor passages are outside the clause.

## Known limits

- СН РК 3.02-10-2011 5.3.7 (ODVO) runs only when the building use is preschool. An ODVO built into a residential or
  multifunctional building is not evaluated.
