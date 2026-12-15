# KZ norms wave 5 skipped clauses

Wave 5 screened 154 unimplemented `ifc_geometry` rows in the draft register and added eight advisory checks. The other 146 rows are listed below.

## Scope of the eight checks

- СП РК 3.02-101-2012 4.2.20 reads `Axiom_KzNorm.Headroom` for spaces declared as egress routes. Record the minimum clear height beneath obstructions, including sprinkler heads.
- СП РК 3.02-101-2012 4.6.6 checks the maximum measured threshold height for modeled doors. A zero height represents a flush passage. The need for a threshold and changes in floor level are outside the height check.
- СП РК 3.02-107-2014 4.2.2.19 uses the IFC declaration `Axiom_KzNorm.IntermediateStraightFlightLanding` to identify intermediate landings in straight flights.
- СП РК 3.02-108-2013 4.4.1.2 checks the finished ceiling height of offices. The location of individual services needs separate evidence.
- СП РК 3.06-101-2012 4.3.2.14 checks the declared clear width of accessible interior doors. Wheelchair passing spaces are specified separately in Annex Ж.
- СП РК 3.06-101-2012 4.3.2.22 checks the declared clear width of accessible ramp flights.
- СП РК 3.06-101-2012 4.3.2.41 uses `Axiom_KzNorm.InterbuildingPassage` to identify corridors and passages to another building. Use a clear width declaration where the usable passage differs from the space footprint.
- СП РК 3.06-101-2012 4.3.6.9 checks the floor area for one or two workstations using `Axiom_KzNorm.AccessibleVisitorReception` and `Axiom_KzNorm.WorkstationCount`. The arrangement of larger shared service zones needs a separate check.

The public and accessibility checks use the building-use categories currently recognized by the engine. The register also lists multifunctional buildings, which do not yet have a recognized building-use category.

## Skipped register rows

| Register row | Reason |
| --- | --- |
| СН РК 3.02-11-2011 5.3.10 | Requires a separate workshop exit route and evidence that a vestibule is insulated or the corridor serves only the permitted rooms. |
| СН РК 3.02-11-2011 5.4.3.6 | Requires tracing routes to the school-wide centre through classified teaching sections. |
| СН РК 3.02-11-2011 5.4.3.12 | Requires tracing gym access from changing rooms and corridors, including prohibited transit through teaching sections. |
| СН РК 3.02-11-2011 5.4.3.15 | The quote gives no measurable separation for toilet entrances near teaching rooms. |
| СН РК 3.02-11-2011 5.4.3.16 | Requires checking stall enclosure geometry and accessible toilet provisions referenced elsewhere. |
| СН РК 3.02-11-2011 5.6.3.5 | Light fixture alignment and independent switching by row require fixture positions and circuit assignments. |
| СН РК 3.02-13-2014 5.7.4 | The excerpt requires provision of a ramp and gives no size or slope limit. |
| СН РК 3.02-13-2014 5.7.6 | Requires the pedestrian and carriageway boundaries and the location of the curb ramp. |
| СП РК 3.02-113-2014 4.2.7 | Window sizes alone cannot establish the basement window count per floor area and required window wells. |
| СП РК 3.02-113-2014 4.2.9 | Roof height, roof form and guard geometry require a finished roof and railing model. |
| СП РК 3.02-113-2014 4.2.12 | Requires tracing exterior discharge from every stairwell through doors and vestibules. |
| СП РК 3.02-113-2014 4.2.14 | Requires classified type-2 fire barriers and distance measured along the ward corridor. |
| СП РК 3.02-113-2014 4.3.1.10 | Requires measuring site drives against both longitudinal sides of the building perimeter. |
| СП РК 3.02-113-2014 4.3.1.25 | Requires terrain grade and the lengths and spacing of level sections along site paths. |
| СП РК 3.02-113-2014 4.3.2.1 | Requires reliable above-grade storey counts, ward age groups and psychiatric ward classification. |
| СП РК 3.02-113-2014 4.3.2.2 | The quote refers to exceptions in 4.3.2.3, and room headroom does not measure storey height. |
| СП РК 3.02-113-2014 4.3.2.9 | Requires direction of daylight and depths measured relative to the window wall for each clinical use. |
| СП РК 3.02-113-2014 4.3.2.10 | Requires a complete ward bed inventory and the applicable per-bed hygiene criteria. |
| СП РК 3.02-113-2014 4.3.2.11 | Requires positioned patient beds, the finished window wall and ward-specific bed clearances. |
| СП РК 3.02-113-2014 4.3.2.13 | Requires classifying the corridor's end windows and light pockets. |
| СП РК 3.02-113-2014 4.3.2.27 | Requires basement or plinth classification and the complete list of room uses and exceptions. |
| СП РК 3.02-113-2014 4.3.6.12.15 | Requires counting dental chairs and distinguishing which additional chairs carry a universal dental unit. |
| СП РК 3.02-113-2014 4.5.6.6 | Requires checking a trolley's swept passage through lift doors and cabin geometry. |
| СП РК 3.02-113-2014 4.5.6.8 | Requires locating nightlights relative to each ward door and the finished floor. |
| СП РК 3.02-113-2014 4.6.12 | Cabin width and depth need oriented finished dimensions, and the clause also specifies fixture and grab-bar arrangements. |
| СП РК 3.02-113-2014 4.6.13 | Requires measuring wheelchair approach and turning space around installed obstacles. |
| СН РК 3.02-01-2023 5.2.14 | Requires tracing independent entrances and exits for built-in rooms. |
| СП РК 3.02-101-2012 3.1.1 | Defines the height datum for a particular purpose and gives no universal height limit. |
| СП РК 3.02-101-2012 4.1.6 | Requires identifying drive-through passages and testing their spacing along the building perimeter. |
| СП РК 3.02-101-2012 4.2.13 | Requires locating rated partitions and verifying whether the building is sectional. |
| СП РК 3.02-101-2012 4.2.14 | Requires combining window sizes, counts, window well depths and opening area relative to the basement floor area. |
| СП РК 3.02-101-2012 4.2.25 | Requires apartment and section grouping, floor area, height above grade and independent exit paths. |
| СП РК 3.02-101-2012 4.2.26 | Requires storey and area classification and a count of qualifying type-1 stairs. |
| СП РК 3.02-101-2012 4.2.30 | Requires identifying the external air zone and associated stairwell, guards, door axes and glazing. |
| СП РК 3.02-101-2012 4.2.32 | Requires route distances between dwelling doors, stair-lift cores and fire partitions. |
| СП РК 3.02-101-2012 4.4.3.3 | Requires measuring the openable sash area served by each storey of each L1 stairwell and checking the exception. |
| СП РК 3.02-101-2012 4.4.3.7 | Requires measuring roof lighting and gaps between stair flights or identifying a qualifying shaft. |
| СП РК 3.02-101-2012 4.4.3.16 | The excerpt gives a permitted width without its surrounding applicability context. The headroom check needs clearance above the actual flight. |
| СП РК 3.02-101-2012 4.4.4.24 | Requires mapping varying headroom over floor area beneath a roof of known pitch. |
| СП РК 3.02-101-2012 4.4.4.30 | Requires grouping all spaces of a two-level apartment and identifying its internal stair. |
| СП РК 3.02-101-2012 4.6.8 | Requires measuring the toilet clearance in relation to the actual door swing. |
| СП РК 3.02-101-2012 4.6.11 | Requires stairwell connectivity and both filled and unfilled openings. There is no shared clear-opening measurement for those cases. |
| СП РК 3.02-101-2012 Прил. А А.1 | Defines the floor-area calculation method without a pass or fail threshold. |
| СП РК 3.02-101-2012 Прил. А А.2 | Defines the floor-area boundary at the railing without a pass or fail threshold. |
| СП РК 3.02-101-2012 Прил. А А.3 | Refers to the separate public-building area calculation method. |
| СП РК 3.02-101-2012 Прил. А А.4 | Defines an exterior footprint calculation without a pass or fail threshold. |
| СП РК 3.02-101-2012 Прил. А А.5 | Requires the ceiling elevation relative to the mean design grade and the intended storey-count calculation. |
| СП РК 3.02-101-2012 Прил. А А.6 | Defines how to split the building volume at the design datum. |
| СП РК 3.02-101-2012 Прил. А А.7 | Defines an aggregate residential area calculation by ownership and use. |
| СП РК 3.02-101-2012 Прил. А А.8 | Requires grouping rooms by dwelling and applying several weighting and headroom rules to subareas. |
| СП РК 3.02-101-2012 Прил. Б Таблица Б.1 прим. 3 | Requires clear lift cabin dimensions and a verified rated load. |
| СН РК 3.02-07-2014 5.3.2.5 | Requires tracing below-grade discharge and checking the continuity and rating of a separating partition. |
| СП РК 3.02-107-2014 4.1.4 | The allowed area reduction depends on the normative base room area and whether the room is built into a residential building. |
| СП РК 3.02-107-2014 4.1.9 | Requires the minimum and mean height across a varying ceiling, plus the required room height by use. |
| СП РК 3.02-107-2014 4.1.12 | Requires measuring drive-through envelopes and checking perimeter spacing between stairwell passages. |
| СП РК 3.02-107-2014 4.2.1.55 | Requires identifying independent egress routes from classified stage and service areas. |
| СП РК 3.02-107-2014 4.2.2.1 | Requires checking exit count and dispersal for each listed preschool use. |
| СП РК 3.02-107-2014 4.2.2.3 | Requires measuring guard height and gaps, with different conditions for preschools, mesh and porch steps. |
| СП РК 3.02-107-2014 4.2.2.15 | The quote ends at the indoor ramp limit. Outdoor and inpatient slope limits in the mapping are absent from the excerpt. |
| СП РК 3.02-107-2014 4.2.2.27 | Requires identifying fire ladders and measuring separation along the exterior façade while excluding the main façade. |
| СП РК 3.02-107-2014 4.2.2.56 | Requires tracing long corridors and locating and classifying their separating partitions and doors. |
| СП РК 3.02-107-2014 4.2.2.57 | Requires finding floor level changes and verifying guards or equivalent protection. |
| СП РК 3.02-107-2014 4.2.2.63 | Requires fire-design building height and axes of doors serving the same stair route. |
| СП РК 3.02-107-2014 Прил. Б Б.1 | Defines total-area aggregation and exclusions without a pass or fail threshold. |
| СП РК 3.02-107-2014 Прил. Б Б.2 | Defines useful-area aggregation and exclusions without a pass or fail threshold. |
| СП РК 3.02-107-2014 Прил. Б Б.3 | Minimum dimensions qualify niches for an area sum, and the rule needs the niche boundaries. |
| СП РК 3.02-107-2014 Прил. Б Б.4 | The stated headroom is an area-calculation exclusion for specified spaces. |
| СП РК 3.02-107-2014 Прил. Б Б.5 | Requires clipping the floor area by the local height under a sloping ceiling. |
| СП РК 3.02-107-2014 Прил. Б Б.6 | Defines how to split enclosed volume at project zero. |
| СП РК 3.02-107-2014 Прил. Б Б.7 | Defines a footprint calculation including projections and through-passages. |
| СП РК 3.02-107-2014 Прил. Б Б.8 | Requires storey classification and comparing the plinth ceiling with average design grade. |
| СП РК 3.02-107-2014 Прил. Б Б.9 | The building height datum and procedure are defined by another standard. |
| СП РК 3.02-107-2014 Прил. Б Б.10 | Defines retail-area aggregation by room use without a pass or fail threshold. |
| СН РК 3.02-08-2013 5.1.6 | Defines a floor-area sum by finished enclosure boundary and floor type. |
| СН РК 3.02-08-2013 5.1.7 | Defines how to include mansard areas in the area sum. |
| СП РК 3.02-108-2013 4.1.3 | Requires climate subregion IVA and mobile-building status to disambiguate the room-height allowance. |
| СП РК 3.02-108-2013 4.2.9 | The required widths depend on the workforce including people with musculoskeletal impairments. |
| СП РК 3.02-108-2013 4.4.3.1 | Requires measuring clear lift cabin dimensions and identifying the door and accessibility designation. |
| СП РК 3.02-108-2013 4.4.3.4 | Requires the number of lift rows and cabin depth to set the lift-lobby width limit. |
| СН РК 3.02-09-2023 5.3.3 | Requires checking emergency service access around the building perimeter. |
| СП РК 3.02-109-2012 4.3.15 | Requires a walkable route to a classified fire lift and the correct 50 m level datum. |
| СП РК 3.02-109-2012 4.4.1.9 | The current norms engine has no multifunctional building-use category. Conference hall size classes also need IFC evidence. |
| СП РК 3.02-109-2012 4.4.3.14 | Requires locating the control panel relative to the lift shaft. |
| СН РК 3.02-10-2011 5.3.7 | Requires tracing independent exterior exits and excluding school transit paths through preschool spaces. |
| СП РК 3.02-110-2012 4.2.3 | Requires identifying the special-education site type and measuring its surveyed plot area. |
| СП РК 3.02-110-2012 4.4.2.8 | Requires measuring bed row and headboard spacing relative to the actual furniture layout. |
| СП РК 3.02-110-2012 4.4.4.4 | Requires guard measurements and other design conditions beyond a room dimension. |
| СП РК 3.02-110-2012 4.8.2 | The quote states a slope in millimetres without a run. It also requires surface and barrier checks beyond the stated width. |
| СН РК 2.02-01-2023 5.2.1 | Requires tracing the flat roof exit to a classified type-3 stair. |
| СН РК 2.02-01-2023 5.2.4 | The quote requires dispersed exits and supplies no numeric separation. |
| СН РК 2.02-01-2023 5.2.6 | Requires verifying crawl-space exits are isolated from the common stairwells. |
| СН РК 2.02-01-2023 5.2.7 | Requires tracing crawl-space exits all the way outdoors. |
| СН РК 2.02-01-2023 5.2.8 | Requires obstruction clearances and identifying pipe contents and excluded equipment. |
| СН РК 2.02-01-2023 5.3.6 | Requires tracing egress routes to exclude lift shafts and escalators. |
| СН РК 2.02-01-2023 5.3.7 | Prohibits a stair form on egress routes without giving a dimensional limit. |
| СН РК 2.02-01-2023 5.3.8 | Requires comparing individual treads across flights and stairwell rather than reading one nominal going. |
| СН РК 2.02-01-2023 5.3.9 | Requires comparing the actual risers across flights and stairwell rather than reading one nominal height. |
| СН РК 2.02-01-2023 5.3.11 | Requires checking vertical continuity of the protective enclosure against the floor and slab or roof. |
| СН РК 2.02-01-2023 5.3.12 | Requires finding partition junctions at solid or non-solid sections of the exterior wall. |
| СН РК 2.02-01-2023 5.3.13 | Requires detecting unfilled openings in required separation walls and in concealed voids. |
| СН РК 2.02-01-2023 5.3.17 | Requires tracing basement stair discharge to a classified vestibule. |
| СН РК 2.02-01-2023 5.3.19 | Requires matching each exit level to a landing on a classified type-3 exterior stair. |
| СН РК 2.02-01-2023 5.3.20 | Uses the adjoining flight width as a comparison value and gives no numeric threshold. |
| СН РК 2.02-01-2023 5.3.24 | Requires tracing smoke-free stairwells to distinct rated corridor sections. |
| СН РК 2.02-01-2023 5.3.28 | Requires classifying a passage as an open external air zone. |
| СН РК 2.02-01-2023 5.3.29 | Requires determining internal façade corners and air-zone crossing locations. |
| СН РК 2.02-01-2023 5.3.30 | Requires finding open edges around the classified external air zone and verifying guarding. |
| СН РК 2.02-01-2023 5.3.31 | Requires tracing stairwell discharge and checking the vestibule separation from corridors. |
| СН РК 2.02-01-2023 5.3.32 | Requires finding a qualifying glazed opening at each storey of every L1 stairwell. |
| СН РК 2.02-01-2023 5.3.33 | Requires checking roof glazing and flight gaps or a full-height light shaft. |
| СН РК 2.02-01-2023 5.3.34 | Requires verifying guard provision on egress stairs and gives no dimensional threshold. |
| СН РК 2.02-01-2023 5.3.36 | Requires detecting rooms built into the stairwell enclosure. |
| СН РК 2.02-01-2023 5.3.37 | Requires tracing each classified smoke-free stairwell to an outdoor exit. |
| СН РК 2.02-01-2023 5.3.39 | Requires reconstructing the usable egress route around equipment obstructions. |
| СН РК 2.02-01-2023 5.3.42 | Requires counting stairs served by a common lobby and tracing outdoor discharge. |
| СН РК 2.02-01-2023 5.3.43 | Requires counting shared-lobby stairs and independent direct exits. |
| СН РК 2.02-01-2023 5.3.55 | Requires tracing egress through an atrium and checking which rooms have direct atrium access. |
| СП РК 2.02-102-2022 4.42 | Requires classifying fire-control equipment and measuring installation height above finished floor. |
| СП РК 2.02-102-2022 4.43 | Requires the ceiling material combustibility and its clearance to the fire-control equipment. |
| СП РК 2.02-102-2022 4.44 | Requires vertical and horizontal separation of fire automation devices. |
| СП РК 2.02-102-2022 4.45 | Requires protected-room detector counts and eligibility for the exception in 4.46. |
| СП РК 3.06-101-2012 4.3.1.11 | Requires measuring a site pathway level difference and checking curb ramp provision. |
| СП РК 3.06-101-2012 4.3.2.2 | Requires the finished entrance landing dimensions and crossfall. |
| СП РК 3.06-101-2012 4.3.2.4 | Sports facilities use a wheelchair envelope. The quote supplies no size for that exception. |
| СП РК 3.06-101-2012 4.3.2.24 | Requires measuring longitudinal and transverse ramp-edge kerbs and the adjacent level difference. |
| СП РК 3.06-101-2012 4.3.2.25 | Requires checking railing continuity on both sides and above qualifying drops. It also gives qualified height guidance. |
| СП РК 3.06-101-2012 4.3.2.28 | The register quote ends mid-sentence at the crossfall requirement and the clause needs per-step geometry. |
| СП РК 3.06-101-2012 4.3.2.29 | Requires nosing curvature, exposed step-edge kerbs and adjacent wall geometry. |
| СП РК 3.06-101-2012 4.3.2.30 | The constrained-site exception cannot be established with the existing IFC slope inputs. The quote also gives 8% alongside the nonidentical ratio 1:12. |
| СП РК 3.06-101-2012 4.3.2.31 | Sets a step count rather than a width, height, area or distance, and also governs replacement of single steps. |
| СП РК 3.06-101-2012 4.3.2.36 | Requires distinguishing both horizontal handrail extensions from the sloped segment. |
| СП РК 3.06-101-2012 4.3.2.39 | Requires measuring the usable passage after subtracting furniture and equipment. |
| СП РК 3.06-101-2012 4.3.2.42 | Requires approach clearances to specific equipment and determining where a wheelchair must turn 90 degrees. |
| СП РК 3.06-101-2012 4.3.4.1 | Requires locating served levels and measuring free wheelchair space inside a lift cabin. |
| СП РК 3.06-101-2012 4.3.4.2 | The numeric opening width is a recommendation for a specified construction case, with other cases governed by a design brief. |
| СП РК 3.06-101-2012 4.3.4.3 | Requires measuring the clear approach at each lift and the call-button height above finished floor. |
| СП РК 3.06-101-2012 4.3.4.5 | Requires checking rail arrangement on three cabin sides and measuring rail height and clearance. |
| СП РК 3.06-101-2012 4.3.5.4 | The recommended increase is relative to a baseline apartment area absent from the IFC. |
| СП РК 3.06-101-2012 4.3.5.7 | Requires the occupant mobility category, orientation to the exterior wall and depth of the outdoor room. |
| СН РК 2.04-01-2011 5.2.1 | Requires identifying continuously occupied spaces and checking the daylight exceptions referenced in 5.2.2. |
| СН РК 3.02-37-2013 6.7.6 | Requires proving the ramp serves an occupied roof and covers a separate roof-system standard. |
| СН РК 3.02-37-2013 6.7.7 | Substrate thickness depends on the planting type and the modeled roof layer build-up. |
| СН РК 3.02-37-2013 7.2 | Requires identifying the roof low point and measuring the overflow invert above it. |
| СП РК 3.02-137-2013 9.4 | Requires the drain axis, nearby projections and the local roof depression geometry. |
| СП РК 4.01-101-2012 4.1.6 | Requires the pipe axis and internal water-supply classification. |
| СП РК 4.02-101-2012 7.10.17 | Requires system classification and flow direction to establish the signed duct slope. |
