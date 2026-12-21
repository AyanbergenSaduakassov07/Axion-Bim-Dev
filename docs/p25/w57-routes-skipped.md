# Wave 7 route checks and deferred clauses

The register at this revision represents unimplemented clauses by omitting the
`implemented` key. Wave 7 implements ten Bucket C clauses. These are draft
checks for the building uses already recognized by the norms engine.

## IFC evidence for the ten checks

Use the listed scope flags on `IfcSpace` in `Axiom_KzNorm`. A true flag marks
the space as in scope. An explicit false excludes it.

| Register clause | Scope flag | IFC evidence |
| --- | --- | --- |
| СН РК 3.02-11-2011 5.4.3.6 | `SchoolCentre` | Declare the complete set of designed access paths in `SchoolCentreRoutes`, ordered from the centre to their access origins. Classify the centre and spaces along each path with the boolean `TeachingSection`. The check covers the prohibition on passage through teaching sections, applied only to the spaces between the centre and the origin; the centre and the origin themselves may be teaching sections. |
| СП РК 3.02-113-2014 4.2.12 | `StairwellDischarge` | Tag the stairwell space at the discharge level. The graph must show a direct outdoor exit or one via a directly adjoining space classified by the boolean `DischargeLobby`. |
| СП РК 3.02-107-2014 4.2.1.55 | `StageServiceEgress` | Tag each listed stage or service space. Distinct doors declared with `Pset_DoorCommon.FireExit` count if they lead outside with no return through the subject space. Exits may converge downstream. An unclassified opening can leave the count unresolved. |
| СН РК 2.02-01-2023 5.2.6, 5.2.7 | `CrawlSpace` | Declare every designated exit in `EgressRoutes`. Use the boolean `CommonStairwell` on intermediate spaces to check separation. Each exit must also lead directly outdoors. |
| СН РК 2.02-01-2023 5.3.31 | `StairwellDischarge` | As for healthcare discharge. An adjoining lobby used as an alternative must also declare `LobbySeparatedFromCorridors` to record partitions with doors. |
| СН РК 2.02-01-2023 5.3.37 | `SmokeFreeStairwellDischarge` | Tag the discharge space of an Н1, Н2 or Н3 stairwell. Declare every designated exit in `EgressRoutes`. The register text says "наружу" without "непосредственно": a route that is just `OUTSIDE` passes, a route that ends in a space fails, and any other verified route ending outside (for example through a vestibule) is reported as insufficient data pending a recorded reading of the clause, never as a failure. |
| СН РК 2.02-01-2023 5.3.42, 5.3.43 | `SharedDischargeLobby` | Declare the complete inventory of stairwell discharge spaces in `StairwellDischargeIds` as whitespace-separated GlobalIds. Each stairwell must be adjacent to the lobby in the graph. The check counts stairwells with a separate direct outdoor exit, rounding up for an odd inventory above two. |
| СН РК 2.02-01-2023 5.3.55 | `CheckAtriumEgress` | Declare every designed path in `EgressRoutes`. Classify spaces on the path with the boolean `Atrium`; a room with a direct graph connection to an atrium may evacuate through it. |

For `SchoolCentreRoutes` and `EgressRoutes`, put one path on each line with
whitespace-separated space GlobalIds. Omit the origin space carrying the
property. End each `EgressRoutes` line with `OUTSIDE`. An exit directly outdoors
is a line containing only `OUTSIDE`. The graph verifies each declared link.
Applicability, the completeness of the declared route inventories and declared
construction properties depend on the model author. The graph does not measure
travel lengths or infer fire ratings.

## Deferred Bucket C clauses

| Register row | Evidence still needed |
| --- | --- |
| СН РК 3.02-11-2011 5.3.10 | Separate workshop route, vestibule insulation or the full inventory of teaching-room connections to a qualifying corridor. |
| СН РК 3.02-11-2011 5.4.3.12 | Designed gym and changing-room access paths with door and room roles. |
| СН РК 3.02-11-2011 5.4.3.15 | A source-backed separation criterion for toilet entrances near teaching rooms. |
| СН РК 3.02-13-2014 5.3.7 | Basement connections plus pressurization exceptions and lobby door hardware. |
| СП РК 3.02-113-2014 4.2.10 | Floor and rated-compartment exit inventory, fire use, height, area, occupancy and type-2 door for the exception. |
| СП РК 3.02-113-2014 4.2.14, 4.3.2.13 | Ward corridor dimensions, rated barriers or daylight openings and light pockets, respectively. |
| СН РК 3.02-01-2023 5.2.14 | Built-in public areas and an inventory of their ordinary and evacuation entrances separated from dwellings. |
| СП РК 3.02-101-2012 4.1.6, 4.2.13 | Drive-through clearance and perimeter spacing, or rated partition continuity and residential section boundaries. |
| СП РК 3.02-101-2012 4.2.22 | Door swing relative to the directional route and evidence for the listed exceptions. |
| СП РК 3.02-101-2012 4.2.25–4.2.27 | Apartment grouping, exit counts by floor or section, height and fire classifications. Emergency exits and alternative stair provisions need the referenced criteria. |
| СП РК 3.02-101-2012 4.2.30, 4.2.32 | Open external air zone and its geometry and fittings, or corridor travel distances and partition locations. |
| СП РК 3.02-101-2012 4.4.3.3, 4.4.3.7, 4.4.4.30, 4.6.11 | Complete stairwell enclosure and opening inventories, glazing and clear gaps, or grouping and tracing within two-level dwellings. |
| СН РК 3.02-07-2014 5.3.1.30, 5.3.2.5, 5.4.3.9 | Complete rated storage enclosure, split basement discharge and continuous rated partition, or smoke-free stair siting and smoke-control calculations. |
| СП РК 3.02-107-2014 4.1.12, 4.2.2.1 | Drive-through geometry and spacing; preschool exit dispersal needs a source-backed criterion and grouped units, verandas, terraces and roof spaces. |
| СП РК 3.02-107-2014 4.2.2.31, 4.2.2.56, 4.2.2.63 | Measured travel paths, density and fire classifications; corridor subdivision lengths and rated doors; linked door axes at the applicable building height. |
| СП РК 3.02-109-2012 4.3.15, 4.3.26 | A supported multifunctional building classification, fire-lift assignment by compartment, and the proper level datum. |
| СН РК 3.02-10-2011 5.3.7 | Complete school, preschool and residential separation with independent discharge and identified school transit routes. |
| СП РК 3.02-110-2012 4.3.4, 4.3.10 | Classified protected corridor sections, closer and seal evidence, and complete fire-rated separation of built-in preschool spaces. |
| СН РК 2.02-01-2023 5.2.1, 5.2.2, 5.2.4, 5.2.8 | Roof-to-type-3 stair classification; complete excerpt and inventories of disallowed exit devices; source-backed exit dispersal criteria; pipe and obstruction clearances. |
| СН РК 2.02-01-2023 5.3.6, 5.3.7 | Element-level path evidence for lift shafts, escalators and each stair's form, including elements the graph does not model as passages. |
| СН РК 2.02-01-2023 5.3.11–5.3.13 | Continuous rated enclosure geometry and resolved wall, partition and concealed-void openings. |
| СН РК 2.02-01-2023 5.3.17, 5.3.19 | Basement and plinth destinations with the type-2 link to the second floor; type-3 stair landing elevations and exit levels. |
| СН РК 2.02-01-2023 5.3.21–5.3.24 | Building-wide stairwell inventory, F5 and height classification, or rated corridor sections and their distinct smoke-free stair connections. |
| СН РК 2.02-01-2023 5.3.28–5.3.30 | External air-zone and façade classification, corner geometry, open edges and guards. |
| СН РК 2.02-01-2023 5.3.32–5.3.36, 5.3.39 | Glazing and guard geometry; stairwell enclosure, built-in rooms, and equipment or installation inventories and usable clear paths. |
| СН РК 2.02-01-2023 5.3.44, 5.3.54 | Full swing exceptions, door roles and service-shaft hatches, and building height where applicable. |
| СП РК 3.06-101-2012 4.3.1.11, 4.3.2.2, 4.3.2.23, 4.3.2.39, 4.3.2.42 | Site and landing geometry, ramp enclosure ratings, and unobstructed accessible routes around furniture and equipment. |
| СП РК 3.06-101-2012 4.3.4.1, 4.3.4.3, 4.3.5.4 | Lift served levels and approach geometry, or the design baseline for the recommended area increase. |
| СН РК 3.02-37-2013 6.7.6 | Route to an occupied roof and the referenced roof-system criteria. |
