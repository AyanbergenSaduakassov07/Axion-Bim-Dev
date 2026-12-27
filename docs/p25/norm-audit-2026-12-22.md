# Norm audit 2026-12-22 (AI review, not the G-10 specialist sign-off)

Advisory summary of two AI audits of `standards/kz/norm-register.yaml` rules (reports A and B). It does not replace the
KZ specialist review (G-10, `review_status: draft`). Policy applied: no invented thresholds; any part of a clause a rule
cannot decide returns `insufficient_data` with a "Decidable after" note, never a bare PASS.

## Fixed (branch `agent/normfix`)

| Finding | Clause | Fix |
| --- | --- | --- |
| Wrong scope | 2.02-01 5.3.20 | Landing width now applies to every building use. |
| False PASS | 3.02-101 4.2.25, 4.2.26 | Small-storey exits need `EmergencyExitsForApartmentsAbove15m` / `EndExitsToType3Stairs`; otherwise insufficient. |
| False PASS | 3.02-101 4.2.13 | Uses declared `CompartmentArea` and `SeparatedByType1Partitions`; no floor-area fallback. |
| False PASS | 3.02-113 4.3.2.9 | Room depth class (`RoomDepthClass`) declared; missing is insufficient. |
| False PASS / FAIL | 3.02-101 4.4.2.13, 4.4.2.5 | Porch needs `HasCanopyOverSteps`; concierge checks WC with sink and no sleeping place. |
| False FAIL | 3.02-113 4.2.14 | Declared `CorridorLength` <= 42 m passes. |
| False PASS | 3.02-107 4.2.2.19, 4.1.6, 4.2.2.34 | Landing reads `ClearDepth`; bath capacity declared; exit-width table is FAIL-or-insufficient only. |
| False PASS | 3.02-108 4.2.7 | Exit-width table is FAIL-or-insufficient only. |
| False PASS | 3.02-110 4.4.4.4, 4.4.4.18 | Guard conditions declared; natural-light ratio needs the calculation (insufficient). |
| False FAIL | 3.02-101 4.4.3.3, 4.4.4.24, 4.4.3.16 | Openable sash area summed per storey; only `AreaBelow2_5mPercent <= 50`; only `Headroom >= 2`. |
| False FAIL | 2.02-01 5.3.51 | FAIL only when a stairwell or pressurised-lobby door flag is declared. |
| Lower risk | 2.02-01 5.3.7 | Spiral flights (`IfcStairFlight` SPIRAL) inside a plain stair now fail. |
| Lower risk | 3.06-101 4.3.2.5 | Undeclared door role is `not_evaluated`, not `not_applicable`. |
| New (audit B Table 2) | 3.02-109 4.4.1.9, 4.4.3.3, 4.3.26, 4.3.15, 4.4.3.14; 2.02-01 5.2.2 | Implemented as declared-scope rules in `geometry15.py`; 5.2.2 is fail-only (blocked operation types or turnstile), a clean door stays insufficient. |

Coverage after this round (as recorded then): 206 of 246 checkable clauses (19 derived, 187 declared).

Coverage after W69: 222 of 256 checkable clauses (19 derived, 203 declared). Four more (3.06-101 4.3.2.4, 4.3.2.14,
4.3.2.22, 4.3.2.30) are run by `KZ-MGN-*` and marked `implemented_by`. The checkable total grew because 16 former
`needs_input` rows became declared checks and 7 definition rows became `reference`. Every other clause carries
`decidable_after` in the register and is reported as `insufficient_data`.
`docs/p25/w66-skipped.md` corrected: multifunctional use is supported when `"multifunctional"` is in `object_types`.

## Deferred

- W68e: 3.02-101 4.2.21 (`KZ-NORM-3.02-101-2012-4.2.21`) was already implemented; the earlier "2.02-01 4.2.21" label was wrong. 3.02-137 9.4 (`KZ-NORM-3.02-137-2013-9.4`) covers only the axis distance to the parapet (`AxisDistanceToParapet` >= 0,6 м) and the depression (15-20 мм, radius >= 0,5 м); distances to the other projecting parts of the building named in the quote are not read. 3.06-101 4.3.2.4, 4.3.2.14, 4.3.2.22, 4.3.2.30 are implemented by `KZ-MGN-001`, `KZ-MGN-001`, `KZ-MGN-003`, `KZ-MGN-002` but stay unregistered (the register invariant maps `implemented` to `KZ-NORM-` rules only). 3.02-113 4.3.2.11 is implemented in part as `KZ-NORM-3.02-113-2014-4.3.2.11`: only the bed-to-window-wall distance (>= 0,9 м, beds in rows parallel to window walls, radiology wards excluded) is read, each condition from its own declared input; the bed-end (1,6 or 1,2 м) and side-spacing parts are not checked (measuring points by layout and ward kind are not fixed by the quote), so a pass stays `insufficient_data`. 3.02-101 4.4.4.30 (quote cut after "6") and 2.02-01 5.3.44 (egress direction and exceptions) are `needs_input` in the register.
- Quote problems still open (truncated source text): 3.02-101 4.4.4.30; 3.02-113 Table 3. Others (2.02-01 5.3.26; 3.02-107 4.2.2.3, 4.2.2.63; 3.02-110 4.4.3.9; 3.06-101 4.3.2.28) were already implemented against their register quotes.
- Needs new inputs or unclear text: 3.02-101 4.4.3.17 lifts; 4.2.21 AccessibleDwelling; 2.02-01 5.3.8/5.3.9 stairwell grouping, 5.3.52 airlock doors, 5.2.1, 5.2.4, 5.3.10; 3.02-11 5.4.3.14 ("spacious"), 5.4.3.15, 5.4.3.16; 3.02-110 4.4.3.13; 3.02-113 4.3.2.2; 3.06-101 4.3.1.11, 4.3.4.2, 4.3.5.4; 2.04-01 5.2.1; 2.04-107 5.1.4; 4.8.2; table-7 notes; annex definitions.
- Caveats on new rules (updated W68): 4.4.3.3 (3.02-109) now needs `Axiom_KzNorm.LiftUse` (`passenger`, `freight` or `fire`) on an `ELEVATOR`; an undeclared use is `insufficient_data`, freight and fire lifts are `not_applicable`. 4.3.26 needs `FireCompartmentCount` (only 1 is decided) and `UndergroundStoreyCount` (2 or more stays `insufficient_data`); 4.4.1.9 conference halls are in scope only through `MultiUseOfficeScope`.
- W68: 2.02-01 5.2.2 doors with `Pset_DoorCommon.FireExit` unset are `not_evaluated` unless their operation or `Turnstile` would already break the clause (then `insufficient_data` asks for the flag); blocked operations now include `DOUBLE_DOOR_SLIDING` and IFC4 `LIFTING_*`.
- W68 label gap: PASS rows of rules that read `RoomDepthClass`, `MobilityGroup`, `RoomHeightKind`, `ThroughPassageCase` or `AdjacentArrangement` through a raw `get_pset` carry no `basis`/`declared_inputs` label (under-labelled, never over-labelled); route them through `note_input` later.

## New `Axiom_KzNorm` inputs (W67 review)

Models exported before these inputs existed turn the listed results into `insufficient_data` until the author adds them:

| Input | On | Clause | Values and effect |
| --- | --- | --- | --- |
| `FireCompartmentCount` | `IfcBuilding` | 3.02-109 4.3.26 | whole number; 1 is decided, any other value stays insufficient (count per compartment needed) |
| `UndergroundStoreyCount` | `IfcBuilding` | 3.02-109 4.3.26 | whole number; 2 or more stays insufficient (fire lift of the underground space) |
| `LiftUse` | `IfcTransportElement` | 3.02-109 4.4.3.3 (speed of passenger lifts in high-rise buildings) | `passenger`, `freight` or `fire`; only `passenger` is checked |

W69: FAIL results of declared rules now carry the label too, and the raw `Axiom_KzNorm` reads listed above are noted.
A result decided by name or geometry alone, with no declared input read, stays `derived`.

PASS rows carry no label in the audit output: passes are only counted (`AuditOutput.counts`) and never become findings, so nothing downstream sees PASS evidence. The check result of a declared rule (register `basis: declared`) does carry `evidence.basis` and `evidence.declared_inputs`, but only when the element holds an `Axiom_KzNorm` input the rule reads (`src/axiom/rules/kz_norms/common.py`); a pass decided by name and measured height alone is not labelled.

Also W68: 2.02-01 5.2.2 doors with `FireExit` unset report `door:fire_exit_unknown` (not the room-tag reason); blocked operations match as substrings, so IFC4.3 `DOUBLE_DOOR_LIFTING_VERTICAL` and `LIFTING_*` fail. L1 windows (3.02-101 4.4.3.3) with no known storey are never summed.
