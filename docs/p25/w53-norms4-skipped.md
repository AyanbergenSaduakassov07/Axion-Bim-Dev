# KZ norms wave 4 skipped clauses

Wave 4 reviewed 35 unimplemented `ifc_property` rows in the draft register and added 10 advisory checks. The 25 remaining rows are listed below.

The school entrance check covers declared heated vestibules. The register gives no measurable threshold for spaciousness. The healthcare surface check reads `IfcCovering` declarations. Surface finishes modeled only as slabs are outside that check. Fire rules use the building-use categories already supported by the norms engine.

| Register row | Reason |
| --- | --- |
| СН РК 3.02-11-2011 5.3.14 | Electrical, communications and fire systems are governed by referenced regulations that establish the actual requirements. |
| СН РК 3.02-11-2011 5.4.2.2 | Room groups and specialist classrooms must be compared with the school's curriculum and room programme. |
| СН РК 3.02-13-2014 5.3.7 | Evaluating basement connections, the pressurization exception and lobby door closers together requires linked shafts, stairwells, lobbies and doors. |
| СП РК 3.02-101-2012 4.2.22 | The swing exceptions depend on room classification, occupancy, area and exit destination alongside the door's swing direction. |
| СП РК 3.02-101-2012 4.2.27 | The corridor-type exception requires storey counts, stairwell classification and an aggregate percentage. |
| СН РК 3.02-07-2014 5.3.1.30 | Both compartment doors and barriers around rare collections must be evaluated across the storage enclosure. |
| СН РК 3.02-07-2014 5.4.3.9 | Stairwell access and siting require geometry or topology, and smoke-control sizing requires calculations. |
| СП РК 3.02-109-2012 4.3.26 | Fire lifts must be counted per fire compartment with building height and underground storey count. |
| СП РК 3.02-109-2012 4.4.3.3 | Lift speed requires a unit-aware velocity measure. |
| СП РК 3.02-110-2012 4.3.4 | Closers and seals alone leave the independent corridor routes from each preschool group unchecked. |
| СП РК 3.02-110-2012 4.3.9 | The permitted building fire resistance and structural fire class depend on storey count and declared classifications. |
| СП РК 3.02-110-2012 4.3.10 | The shared-building separation requires fire-barrier type classification and verification of the full partition and slab boundary. |
| СП РК 3.02-110-2012 4.4.4.19 | The opening percentage requires per-room counts, and daylight uniformity requires a separate calculation. |
| СН РК 2.02-01-2023 5.2.2 | The register excerpt stops mid-list, and obstructions such as turnstiles can occur independently of door declarations. |
| СН РК 2.02-01-2023 5.3.10 | Acceptable reaction-to-fire classifications vary with the room and building's functional fire hazard. |
| СН РК 2.02-01-2023 5.3.21 | The single-stairwell condition requires a building-wide count and the relevant F5 fire categories. |
| СН РК 2.02-01-2023 5.3.22 | The building must provide H1 stairwells above the specified height, including cases where no stairwell is modeled. |
| СН РК 2.02-01-2023 5.3.23 | The single-stairwell count, F5 fire category and building height must be evaluated together. |
| СН РК 2.02-01-2023 5.3.35 | The prohibitions span piping, cabinets, exposed wiring and goods-lift exits, with different exceptions for each. |
| СН РК 2.02-01-2023 5.3.44 | The register excerpt ends before the list of swing exceptions. |
| СН РК 2.02-01-2023 5.3.54 | The clause spans several door roles and service-shaft hatches, with applicability tied to building height. |
| СП РК 3.06-101-2012 4.3.2.23 | Ramp and enclosure requirements distinguish fire-resistance criteria and durations (REI 60 and R 120). |
| СП РК 2.04-107-2022 5.1.4 | Evaluating the clause requires layer order, thermal and vapour properties, and separate finish and moisture-protection evidence. |
| СП РК 4.02-101-2012 7.10.15 | Firestopping must be matched to the barrier's rating at each penetration, with exceptions defined by other clauses. |
| СП РК 1.02-114-2018 7.12 | Conformance depends on the authoring software's IFC export capability and the applicable edition of the exchange standard. |

## Interpretation notes (review 2026-12-15)

- 5.2.9: the clause text states no corridor length; the designer declares `CorridorRequiresFireBarrierSections`, otherwise the rule is insufficient_data. No threshold is invented.
- 5.3.51: the source sentence is garbled ("двери лифтовых холлов воздуха"); the rule reads it in the broadest sense, all common-corridor, stairwell and lift-lobby doors.
- 5.4.3.14: only "обогреваемые" is checked, not "просторные"; a pass is advisory.
- 5.3.41: "приборы" is read as appliances; do not tag luminaires or detectors with `DeviceInSmokeFreeStairwell`.
