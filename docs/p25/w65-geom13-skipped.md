# Wave 13 declared-condition checks and deferred clauses

Wave 13 adds 20 advisory checks in `src/axiom/rules/kz_norms/geometry13.py`. Every condition is quoted from the
register clause; no number or exception is added to the norm text. Scope flags and condition flags live in
`Axiom_KzNorm` (heights as IFC length measures, conditions as booleans). An absent scope flag leaves the element
unevaluated; a confirmed failure wins over missing data.

All remaining unimplemented checkable clauses were already named in an earlier skip document, so this wave
re-opens clauses whose earlier reason was "needs geometry or graph tracing" and answers them with a declared
condition, the pattern of waves 10 to 12. Where the register quote is complete and holds a plain requirement,
the declared boolean carries it; Axiom does not derive the fact from the model.

| Clause | Scope flag (class) | Inputs |
| --- | --- | --- |
| СН РК 3.02-11-2011 5.3.10 | `WoodworkShop` (IfcSpace) | one of `ExitOutsideViaVestibule`, `ExitViaCorridorWithoutClassExits` true |
| СН РК 3.02-11-2011 5.4.3.12 | `SchoolSportsHall` (IfcSpace) | `PassageThroughTeachingSections` false; `EntranceFromChangingOrSeparateCorridor` true |
| СН РК 3.02-11-2011 5.6.3.5 | `TeachingRoomLighting` (IfcSpace) | `LuminaireRowsParallelToWindowWall`, `RowWiseSwitching` true |
| СП РК 3.02-113-2014 4.3.2.13 | `WardSectionCorridor` (IfcSpace) | `LitViaEndWindowsOrLightPockets` true |
| СН РК 3.02-13-2014 5.7.4 | `WheelchairPatients` (IfcBuilding) | `HasWheelchairRamps` true |
| СП РК 3.02-110-2012 4.3.4 | `StairConnectingCorridor` (IfcSpace) | `DividedBySelfClosingDoors`, `DoorsHaveSealedClosures`, `GroupCellsExitToDifferentSections` true |
| СП РК 3.02-110-2012 4.3.10 | `PreschoolBuiltIn` (IfcSpace) | `SeparatedByFirePartitionType1`, `SeparatedByFloorType3` true |
| СН РК 3.02-01-2023 5.2.14 | `PublicRoomInResidential` (IfcSpace) | `EntrancesIsolatedFromResidential` true |
| СН РК 3.02-07-2014 5.3.1.30 | `StorageCompartment` (IfcSpace) | `CompartmentDoorsFireRated` true; with `RareEditionStorage` true also `SeparatedByFireWalls` true |
| СН РК 2.02-01-2023 5.2.8 | `EvacuationCorridor` (IfcSpace) | `HasObstructingEquipmentBelow2m`, `HasGasOrFlammableLiquidPipes`, `HasProhibitedBuiltInCabinets` false |
| СН РК 2.02-01-2023 5.3.35 | `StairwellContentsScope` (IfcSpace) | `HasGasOrFlammableLiquidPipes`, `HasProhibitedBuiltInCabinets`, `HasExposedLightingCables`, `HasFreightLiftExit` false |
| СН РК 2.02-01-2023 5.3.6 | `EvacuationRouteSpace` (IfcSpace) | `RouteThroughLiftShaftOrEscalator` false |
| СН РК 2.02-01-2023 5.3.11 | `CommonEvacuationSpace` (IfcSpace) | `WallsFloorToSlab` true |
| СН РК 2.02-01-2023 5.3.12 | `RouteSeparationWalls` (IfcSpace) | `PartitionsAbutSolidExteriorWall` true |
| СН РК 2.02-01-2023 5.3.13 | `RouteSeparationWalls` (IfcSpace) | `HasUnfilledOpenings` false |
| СН РК 2.02-01-2023 5.3.39 | `StairwellEquipmentScope` (IfcSpace) | `EquipmentObstructsEvacuation` false |
| СН РК 2.02-01-2023 5.3.21 | `SingleStairF5CategoryAB` (IfcSpace) | `SmokeFree` true |
| СН РК 2.02-01-2023 5.3.22 | `StairwellSmokeFreeScope` (IfcSpace) | `BuildingHeight` above 28 requires `SmokeFreeTypeH1` true |
| СН РК 2.02-01-2023 5.3.23 | `SingleStairF5Other` (IfcSpace) | `BuildingHeight` above 28 requires `SmokeFreeTypeH1` true |
| СН РК 2.02-01-2023 5.3.54 | `TallBuildingEvacuationDoor` (IfcDoor) | `BuildingHeight` above 50 requires `IsFireDoor` true |

## Limits of a pass

- Every pass is a declared fact. Axiom does not trace exits, junctions, openings, pipes, cables or lift shafts.
- 5.3.21 and 5.3.23: the flag asserts the building has one stairwell and the fire class and category named in
  the clause. 5.3.22 and 5.3.23 need the stairwell type Н1 declared as `SmokeFreeTypeH1`; the generic
  `SmokeFree` flag (any smoke-free type, Н2 or Н3 included) does not satisfy them. 5.3.22 uses "более 28 м" strictly (28 m itself is exempt).
- 5.3.54: the flag marks a hotel room, apartment or flat egress door, a stairwell door or a shaft door or hatch.
- 5.2.8 and 5.3.35: `HasProhibitedBuiltInCabinets` excludes cabinets for engineering services and fire hydrants,
  as the clause does; `HasExposedLightingCables` excludes low-current wiring, as the clause does.
- 5.3.10 (school): the second option is a corridor "в который нет выходов из классов, учебных кабинетов и
  лабораторий"; the flag asserts that.
- 5.3.1.30: the quote does not define rare editions; the flag is a declaration.

## Not done

| Clause | Reason |
| --- | --- |
| СН РК 2.02-01-2023 5.3.44 | The register quote ends at «за исключением дверей в следующих помещениях:» with no list. |
| СН РК 2.02-01-2023 5.2.4 | «рассредоточено» has no distance or criterion in the quote; a declared boolean would restate it. |
| СН РК 2.02-01-2023 5.2.1, 5.2.2, 5.3.24 | Reasons stand from `w54-geom-skipped.md`, `w57-routes-skipped.md` and `w64-geom12-skipped.md`. |
| СН РК 2.02-01-2023 5.3.10 | Required reaction-to-fire class is not stated; depends on room and building hazard tables not in the register. |
| СН РК 3.02-11-2011 5.4.3.15 | «не следует», no distance given; source gives no testable limit. |
| СН РК 3.02-11-2011 5.3.14, 5.4.2.2, 5.4.3.16 | Out of scope or mixed requirements (`w58-out-of-scope.md`, `w64-geom12-skipped.md`). |
| СН РК 3.02-13-2014 5.3.7, 5.7.6 | 5.3.7 mixes a ban, an exception and a door rule; 5.7.6 needs site geometry. |
| СН РК 3.02-09-2023 5.3.3 | Depends on site roads and surroundings the building model does not carry. |
| СП РК 3.02-113-2014 4.2.7, 4.3.2.1, 4.3.2.2, 4.3.2.11, 4.3.2.27 | Reasons stand from `w61-geom11-skipped.md` and `w64-geom12-skipped.md`. |
| СП РК 3.02-109-2012 (4.3.15, 4.3.26, 4.4.1.9, 4.4.3.3, 4.4.3.14) | Multifunctional buildings only; the engine cannot resolve that use (`w61-geom11-skipped.md`). |
| Area, volume and height methods (3.02-101 Прил. А, 3.02-107 Прил. Б, 3.02-08 5.1.6, 5.1.7, 3.02-101 3.1.1) | Measuring methods, not limits (`w64-geom12-skipped.md`). |
| СП РК 3.06-101-2012 4.3.2.4, 4.3.2.14, 4.3.2.22, 4.3.2.30, 4.3.4.2, 4.3.5.4 | Reasons stand from `w61-geom11-skipped.md`. |
| СН РК 2.04-01-2011 5.2.1, СП РК 2.04-107-2022 5.1.4, СП РК 4.02-101-2012 7.10.15, СП РК 1.02-114-2018 7.12 | Reasons stand from `w54-geom-skipped.md`, `w53-norms4-skipped.md`, `w64-geom12-skipped.md`. |
| СП РК 3.02-107-2014 4.1.9, 3.02-108-2013 4.1.3, 3.02-101-2012 4.4.4.30, СН РК 2.02-01-2023 5.3.21 to 5.3.24 (5.3.24 only) | Reasons stand from `w61-geom11-skipped.md`. |
