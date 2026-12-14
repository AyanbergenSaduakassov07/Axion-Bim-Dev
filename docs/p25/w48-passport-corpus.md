# W48 pilot corpus passport and ТЭП

The case-insensitive path filter for the local `demo/real/pilot-models/` corpus
matches `arc`, `ar`, or `arch` within the corpus-relative path. The size cutoff is
60 MB (60,000,000 bytes).

Each eligible file ran through `uv run axiom passport` offline at revision
`cf6236d`. On this host, `/usr/bin/time -l` could not read `kern.clockrate` in the
sandbox. The successful runs use `/usr/bin/time -p` for wall time and macOS
`getrusage(RUSAGE_CHILDREN).ru_maxrss` for peak RSS, with a fresh timing process
for each model.

Tables preserve each JSON row and its status. STEP IDs (e.g. `#123`) identify the
IFC entity within that file. Values use the JSON units and are rounded to one
decimal. An em dash marks a null measurement or an empty declarations list.

An empty passport field has a null value, blank text, or an empty collection.
Nested paths group repeated entries with `[]`. Counts show empty occurrences out
of the occurrences of that field in the JSON.

## `FM_ARC_DigitalHub.ifc`

Wall time 42.16 s. Peak RSS 266.2 MiB. IFC schema `IFC4`.

Empty top-level passport fields include `map_conversions`, `projected_crs`, `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`, `zones`, `systems`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.Addresses` (1/1)
- `actors[].attributes.FamilyName` (1/1)
- `actors[].attributes.Identification` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses` (1/1)
- `buildings[].attributes.BuildingAddress` (1/1)
- `buildings[].attributes.Description` (1/1)
- `buildings[].attributes.ElevationOfRefHeight` (1/1)
- `buildings[].attributes.ElevationOfTerrain` (1/1)
- `buildings[].attributes.LongName` (1/1)
- `buildings[].attributes.Name` (1/1)
- `buildings[].attributes.ObjectType` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets[].attributes.Description` (1/1)
- `buildings[].property_sets[].members[].attributes.Description` (3/3)
- `buildings[].property_sets[].members[].attributes.Unit` (3/3)
- `buildings[].quantity_sets` (1/1)
- `buildings[].storeys[].addresses` (3/3)
- `buildings[].storeys[].attributes.Description` (3/3)
- `buildings[].storeys[].attributes.Representation` (3/3)
- `buildings[].storeys[].property_sets[].attributes.Description` (3/3)
- `buildings[].storeys[].property_sets[].members[].attributes.Description` (6/6)
- `buildings[].storeys[].property_sets[].members[].attributes.Unit` (6/6)
- `buildings[].storeys[].quantity_sets` (3/3)
- `classifications[].attributes.Description` (1/1)
- `classifications[].attributes.EditionDate` (1/1)
- `classifications[].attributes.Location` (1/1)
- `classifications[].attributes.ReferenceTokens` (1/1)
- `organisations[].attributes.Addresses` (2/2)
- `organisations[].attributes.Description` (2/2)
- `organisations[].attributes.Identification` (2/2)
- `organisations[].attributes.Name` (1/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.LastModifiedDate` (1/1)
- `owner_histories[].attributes.LastModifyingApplication` (1/1)
- `owner_histories[].attributes.LastModifyingUser` (1/1)
- `owner_histories[].attributes.State` (1/1)
- `projects[].attributes.Description` (1/1)
- `projects[].attributes.LongName` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `sites[].addresses` (1/1)
- `sites[].attributes.Description` (1/1)
- `sites[].attributes.LandTitleNumber` (1/1)
- `sites[].attributes.LongName` (1/1)
- `sites[].attributes.ObjectType` (1/1)
- `sites[].attributes.Representation` (1/1)
- `sites[].attributes.SiteAddress` (1/1)
- `sites[].property_sets[].attributes.Description` (1/1)
- `sites[].property_sets[].members[].attributes.Description` (1/1)
- `sites[].property_sets[].members[].attributes.Unit` (1/1)
- `sites[].quantity_sets` (1/1)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#135) | 2.0 | 3.0 | differ |
| `height` (#135, m) | 10.1 | — | not declared |
| `footprint` (#135, m²) | 2964.2 | — | not declared |
| `gross_area` (#135, m²) | 5396.0 | — | not declared |
| `net_area` (#135, m²) | 2838.1 | — | not declared |
| `volume` (#135, m³) | 22988.6 | — | not declared |
| `storey_gross_area` (#150, m²) | 1265.5 | — | not declared |
| `elevation` (#150, m) | -3.7 | -3.4 | differ |
| `storey_gross_area` (#156, m²) | 2911.2 | — | not declared |
| `elevation` (#156, m) | -0.2 | -0.2 | differ |
| `storey_gross_area` (#162, m²) | 1219.4 | — | not declared |
| `elevation` (#162, m) | 3.8 | 3.8 | agree |
| `space_net_area` (#500, m²) | 105.0 | — | not declared |
| `space_net_area` (#1072, m²) | 10.3 | — | not declared |
| `space_net_area` (#1242, m²) | 26.5 | — | not declared |
| `space_net_area` (#1411, m²) | 26.5 | — | not declared |
| `space_net_area` (#1581, m²) | 54.0 | — | not declared |
| `space_net_area` (#1737, m²) | 26.5 | — | not declared |
| `space_net_area` (#1893, m²) | 26.5 | — | not declared |
| `space_net_area` (#2049, m²) | 26.5 | — | not declared |
| `space_net_area` (#2219, m²) | 10.3 | — | not declared |
| `space_net_area` (#2398, m²) | 206.4 | — | not declared |
| `space_net_area` (#3660, m²) | 19.8 | — | not declared |
| `space_net_area` (#4373, m²) | 19.8 | — | not declared |
| `space_net_area` (#4744, m²) | 383.6 | — | not declared |
| `space_net_area` (#6928, m²) | 114.5 | — | not declared |
| `space_net_area` (#7268, m²) | 35.9 | — | not declared |
| `space_net_area` (#7524, m²) | 36.9 | — | not declared |
| `space_net_area` (#7731, m²) | 37.2 | — | not declared |
| `space_net_area` (#7913, m²) | 37.2 | — | not declared |
| `space_net_area` (#8095, m²) | 113.2 | — | not declared |
| `space_net_area` (#8349, m²) | 37.2 | — | not declared |
| `space_net_area` (#8531, m²) | 37.2 | — | not declared |
| `space_net_area` (#8713, m²) | 36.9 | — | not declared |
| `space_net_area` (#8920, m²) | 74.1 | — | not declared |
| `space_net_area` (#9238, m²) | 76.5 | — | not declared |
| `space_net_area` (#9509, m²) | 13.4 | — | not declared |
| `space_net_area` (#9695, m²) | 13.0 | — | not declared |
| `space_net_area` (#10561, m²) | 19.6 | — | not declared |
| `space_net_area` (#11185, m²) | 7.9 | — | not declared |
| `space_net_area` (#11398, m²) | 19.6 | — | not declared |
| `space_net_area` (#11683, m²) | 7.9 | — | not declared |
| `space_net_area` (#12036, m²) | 286.7 | — | not declared |
| `space_net_area` (#15258, m²) | 21.3 | — | not declared |
| `space_net_area` (#15440, m²) | 21.9 | — | not declared |
| `space_net_area` (#15622, m²) | 36.7 | — | not declared |
| `space_net_area` (#15843, m²) | 37.0 | — | not declared |
| `space_net_area` (#16025, m²) | 38.0 | — | not declared |
| `space_net_area` (#16211, m²) | 112.6 | — | not declared |
| `space_net_area` (#16465, m²) | 37.0 | — | not declared |
| `space_net_area` (#16647, m²) | 37.0 | — | not declared |
| `space_net_area` (#16829, m²) | 36.7 | — | not declared |
| `space_net_area` (#17050, m²) | 21.9 | — | not declared |
| `space_net_area` (#17232, m²) | 21.3 | — | not declared |
| `space_net_area` (#17414, m²) | 37.5 | — | not declared |
| `space_net_area` (#17635, m²) | 37.6 | — | not declared |
| `space_net_area` (#17832, m²) | 38.7 | — | not declared |
| `space_net_area` (#18034, m²) | 37.7 | — | not declared |
| `space_net_area` (#18216, m²) | 76.2 | — | not declared |
| `space_net_area` (#18446, m²) | 37.7 | — | not declared |
| `space_net_area` (#18628, m²) | 37.7 | — | not declared |
| `space_net_area` (#18810, m²) | 37.4 | — | not declared |
| `space_net_area` (#19070, m²) | 9.2 | — | not declared |
| `space_net_area` (#19266, m²) | 9.2 | — | not declared |
| `space_net_area` (#19462, m²) | 9.2 | — | not declared |
| `space_net_area` (#19658, m²) | 9.2 | — | not declared |
| `space_net_area` (#19830, m²) | 19.6 | — | not declared |
| `space_net_area` (#20548, m²) | 19.6 | — | not declared |
| `space_net_area` (#21260, m²) | 13.3 | — | not declared |
| `space_net_area` (#21446, m²) | 13.0 | — | not declared |
| `space_net_area` (#21650, m²) | 5.2 | — | not declared |
| `space_net_area` (#22540, m²) | 4.0 | — | not declared |
| `space_net_area` (#22915, m²) | 4.5 | — | not declared |
| `space_net_area` (#23424, m²) | 5.2 | — | not declared |
| `space_net_area` (#24215, m²) | 4.0 | — | not declared |
| `space_net_area` (#24558, m²) | 4.5 | — | not declared |

## `ISSUE_068_ARK_NUS_skolebygg.ifc`

Wall time 166.69 s. Peak RSS 643.6 MiB. IFC schema `IFC2X3`.

Empty top-level passport fields include `map_conversions`, `projected_crs`, `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`, `zones`, `systems`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.Addresses` (1/1)
- `actors[].attributes.FamilyName` (1/1)
- `actors[].attributes.Id` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses[].attributes.Description` (1/1)
- `buildings[].addresses[].attributes.InternalLocation` (1/1)
- `buildings[].addresses[].attributes.PostalBox` (1/1)
- `buildings[].addresses[].attributes.PostalCode` (1/1)
- `buildings[].addresses[].attributes.Purpose` (1/1)
- `buildings[].addresses[].attributes.Town` (1/1)
- `buildings[].addresses[].attributes.UserDefinedPurpose` (1/1)
- `buildings[].attributes.Description` (1/1)
- `buildings[].attributes.ElevationOfRefHeight` (1/1)
- `buildings[].attributes.ElevationOfTerrain` (1/1)
- `buildings[].attributes.LongName` (1/1)
- `buildings[].attributes.Name` (1/1)
- `buildings[].attributes.ObjectType` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets[].attributes.Description` (1/1)
- `buildings[].property_sets[].members[].attributes.Description` (1/1)
- `buildings[].property_sets[].members[].attributes.Unit` (1/1)
- `buildings[].quantity_sets` (1/1)
- `buildings[].storeys[].addresses` (5/5)
- `buildings[].storeys[].attributes.Description` (5/5)
- `buildings[].storeys[].attributes.ObjectType` (5/5)
- `buildings[].storeys[].attributes.Representation` (5/5)
- `buildings[].storeys[].property_sets[].attributes.Description` (5/5)
- `buildings[].storeys[].property_sets[].members[].attributes.Description` (7/7)
- `buildings[].storeys[].property_sets[].members[].attributes.Unit` (7/7)
- `buildings[].storeys[].quantity_sets` (5/5)
- `classifications[].attributes.Edition` (1/2)
- `classifications[].attributes.EditionDate` (2/2)
- `classifications[].attributes.Source` (1/2)
- `organisations[].attributes.Addresses` (2/2)
- `organisations[].attributes.Description` (2/2)
- `organisations[].attributes.Id` (2/2)
- `organisations[].attributes.Name` (1/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.LastModifiedDate` (1/1)
- `owner_histories[].attributes.LastModifyingApplication` (1/1)
- `owner_histories[].attributes.LastModifyingUser` (1/1)
- `owner_histories[].attributes.State` (1/1)
- `projects[].attributes.Description` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `sites[].addresses` (1/1)
- `sites[].attributes.Description` (1/1)
- `sites[].attributes.LandTitleNumber` (1/1)
- `sites[].attributes.LongName` (1/1)
- `sites[].attributes.ObjectType` (1/1)
- `sites[].attributes.Representation` (1/1)
- `sites[].attributes.SiteAddress` (1/1)
- `sites[].property_sets` (1/1)
- `sites[].quantity_sets` (1/1)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#118) | 4.0 | 5.0 | differ |
| `height` (#118, m) | 144.3 | — | not declared |
| `footprint` (#118, m²) | 3558.1 | — | not declared |
| `gross_area` (#118, m²) | — | — | not measurable |
| `net_area` (#118, m²) | 30325.1 | — | not declared |
| `volume` (#118, m³) | 250096.3 | — | not declared |
| `storey_gross_area` (#141, m²) | 534.9 | — | not declared |
| `elevation` (#141, m) | 126.1 | -4.0 | differ |
| `storey_gross_area` (#145, m²) | — | — | not measurable |
| `elevation` (#145, m) | 130.7 | -0.0 | differ |
| `storey_gross_area` (#151, m²) | 2649.5 | — | not declared |
| `elevation` (#151, m) | 135.2 | 4.0 | differ |
| `storey_gross_area` (#157, m²) | 1384.1 | — | not declared |
| `elevation` (#157, m) | 139.3 | 8.1 | differ |
| `storey_gross_area` (#163, m²) | — | — | not measurable |
| `elevation` (#163, m) | 143.4 | 12.0 | differ |
| `space_net_area` (#251, m²) | 3087.4 | 3087.4 | agree |
| `space_net_area` (#374, m²) | 2976.0 | 2976.0 | agree |
| `space_net_area` (#440, m²) | 1253.9 | 1253.9 | agree |
| `space_net_area` (#566, m²) | 252.6 | 252.6 | agree |
| `space_net_area` (#636, m²) | 512.1 | 512.1 | agree |
| `space_net_area` (#723, m²) | 95.2 | 95.2 | agree |
| `space_net_area` (#839, m²) | 65.6 | 65.6 | agree |
| `space_net_area` (#966, m²) | 12.8 | 12.8 | agree |
| `space_net_area` (#1068, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#1277, m²) | 71.4 | 71.4 | agree |
| `space_net_area` (#1392, m²) | 20.9 | 20.9 | agree |
| `space_net_area` (#1496, m²) | 66.8 | 66.8 | agree |
| `space_net_area` (#1629, m²) | 86.8 | 86.8 | agree |
| `space_net_area` (#1733, m²) | 10.9 | 10.9 | agree |
| `space_net_area` (#1875, m²) | 148.6 | 148.6 | agree |
| `space_net_area` (#1973, m²) | 65.9 | 65.9 | agree |
| `space_net_area` (#2090, m²) | 65.2 | 65.2 | agree |
| `space_net_area` (#2190, m²) | 64.5 | 64.5 | agree |
| `space_net_area` (#2309, m²) | 47.0 | 47.0 | agree |
| `space_net_area` (#2408, m²) | 64.5 | 64.5 | agree |
| `space_net_area` (#2509, m²) | 22.2 | 22.2 | agree |
| `space_net_area` (#2638, m²) | 86.9 | 86.9 | agree |
| `space_net_area` (#2757, m²) | 66.6 | 66.6 | agree |
| `space_net_area` (#2859, m²) | 10.5 | 10.5 | agree |
| `space_net_area` (#2959, m²) | 24.0 | 24.0 | agree |
| `space_net_area` (#3074, m²) | 21.0 | 21.0 | agree |
| `space_net_area` (#3191, m²) | 66.3 | 66.3 | agree |
| `space_net_area` (#3291, m²) | 66.9 | 66.9 | agree |
| `space_net_area` (#3437, m²) | 86.3 | 86.3 | agree |
| `space_net_area` (#3540, m²) | 10.8 | 10.8 | agree |
| `space_net_area` (#3643, m²) | 24.0 | 24.0 | agree |
| `space_net_area` (#3745, m²) | 66.0 | 66.0 | agree |
| `space_net_area` (#3861, m²) | 65.3 | 65.3 | agree |
| `space_net_area` (#3961, m²) | 64.9 | 64.9 | agree |
| `space_net_area` (#4084, m²) | 86.9 | 86.9 | agree |
| `space_net_area` (#4185, m²) | 11.1 | 11.1 | agree |
| `space_net_area` (#4302, m²) | 43.9 | 43.9 | agree |
| `space_net_area` (#5159, m²) | 116.2 | 116.2 | agree |
| `space_net_area` (#5256, m²) | 64.6 | 64.6 | agree |
| `space_net_area` (#5397, m²) | 3280.6 | 3280.6 | agree |
| `space_net_area` (#5479, m²) | 23.9 | 23.9 | agree |
| `space_net_area` (#5579, m²) | 7.1 | 7.1 | agree |
| `space_net_area` (#5681, m²) | 10.0 | 10.0 | agree |
| `space_net_area` (#5780, m²) | 9.9 | 9.9 | agree |
| `space_net_area` (#5895, m²) | 75.6 | 75.6 | agree |
| `space_net_area` (#6021, m²) | 55.8 | 55.8 | agree |
| `space_net_area` (#6127, m²) | 8.3 | 8.3 | agree |
| `space_net_area` (#6235, m²) | 7.9 | 7.9 | agree |
| `space_net_area` (#6367, m²) | 70.9 | 70.9 | agree |
| `space_net_area` (#6465, m²) | 9.5 | 9.5 | agree |
| `space_net_area` (#6566, m²) | 14.8 | 14.8 | agree |
| `space_net_area` (#6665, m²) | 24.2 | 24.2 | agree |
| `space_net_area` (#6765, m²) | 17.0 | 17.0 | agree |
| `space_net_area` (#6872, m²) | 14.9 | 14.9 | agree |
| `space_net_area` (#6972, m²) | 9.4 | 9.4 | agree |
| `space_net_area` (#7070, m²) | 14.6 | 14.6 | agree |
| `space_net_area` (#7170, m²) | 10.2 | 10.2 | agree |
| `space_net_area` (#7306, m²) | 70.9 | 70.9 | agree |
| `space_net_area` (#7440, m²) | 75.7 | 75.7 | agree |
| `space_net_area` (#7561, m²) | 55.1 | 55.1 | agree |
| `space_net_area` (#7683, m²) | 43.1 | 43.1 | agree |
| `space_net_area` (#7801, m²) | 48.0 | 48.0 | agree |
| `space_net_area` (#7915, m²) | 9.5 | 9.5 | agree |
| `space_net_area` (#8033, m²) | 61.6 | 61.6 | agree |
| `space_net_area` (#8134, m²) | 10.5 | 10.5 | agree |
| `space_net_area` (#8232, m²) | 18.1 | 18.1 | agree |
| `space_net_area` (#8331, m²) | 16.1 | 16.1 | agree |
| `space_net_area` (#8432, m²) | 5.3 | 5.3 | agree |
| `space_net_area` (#8574, m²) | 281.3 | 281.3 | agree |
| `space_net_area` (#8688, m²) | 9.0 | 9.0 | agree |
| `space_net_area` (#8813, m²) | 31.2 | 31.2 | agree |
| `space_net_area` (#8946, m²) | 28.6 | 28.6 | agree |
| `space_net_area` (#9075, m²) | 27.7 | 27.7 | agree |
| `space_net_area` (#9207, m²) | 14.2 | 14.2 | agree |
| `space_net_area` (#9342, m²) | 19.1 | 19.1 | agree |
| `space_net_area` (#9441, m²) | 6.8 | 6.8 | agree |
| `space_net_area` (#9635, m²) | 22.1 | 22.1 | agree |
| `space_net_area` (#9733, m²) | 11.2 | 11.2 | agree |
| `space_net_area` (#9834, m²) | 6.7 | 6.7 | agree |
| `space_net_area` (#9934, m²) | 11.7 | 11.7 | agree |
| `space_net_area` (#16180, m²) | 265.6 | 265.4 | differ |
| `space_net_area` (#16322, m²) | 90.6 | 90.6 | agree |
| `space_net_area` (#16414, m²) | 10.4 | 10.4 | agree |
| `space_net_area` (#16527, m²) | 30.2 | 50.0 | differ |
| `space_net_area` (#16645, m²) | 30.3 | 30.3 | agree |
| `space_net_area` (#16776, m²) | 60.4 | 60.4 | agree |
| `space_net_area` (#16894, m²) | 40.1 | 40.1 | agree |
| `space_net_area` (#17014, m²) | 41.2 | 41.2 | agree |
| `space_net_area` (#17114, m²) | 39.5 | 39.5 | agree |
| `space_net_area` (#17373, m²) | 22.6 | 22.6 | agree |
| `space_net_area` (#17472, m²) | 11.3 | 11.3 | agree |
| `space_net_area` (#17621, m²) | 29.2 | 29.2 | agree |
| `space_net_area` (#17737, m²) | 15.0 | 15.0 | agree |
| `space_net_area` (#17851, m²) | 18.7 | 18.7 | agree |
| `space_net_area` (#17965, m²) | 16.0 | 16.0 | agree |
| `space_net_area` (#18075, m²) | 11.1 | 11.1 | agree |
| `space_net_area` (#18175, m²) | 3.1 | 3.1 | agree |
| `space_net_area` (#18290, m²) | 5.8 | 5.8 | agree |
| `space_net_area` (#18387, m²) | 8.4 | 8.4 | agree |
| `space_net_area` (#18502, m²) | 9.5 | 9.5 | agree |
| `space_net_area` (#18617, m²) | 9.5 | 9.5 | agree |
| `space_net_area` (#18715, m²) | 5.1 | 5.1 | agree |
| `space_net_area` (#18831, m²) | 22.8 | 22.8 | agree |
| `space_net_area` (#18932, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#19031, m²) | 5.1 | 5.1 | agree |
| `space_net_area` (#19130, m²) | 5.3 | 5.3 | agree |
| `space_net_area` (#19229, m²) | 16.3 | 16.3 | agree |
| `space_net_area` (#19328, m²) | 2.4 | 2.4 | agree |
| `space_net_area` (#19494, m²) | 230.1 | 230.1 | agree |
| `space_net_area` (#19592, m²) | 24.3 | 24.3 | agree |
| `space_net_area` (#19693, m²) | 47.2 | 47.2 | agree |
| `space_net_area` (#19804, m²) | 65.7 | 65.7 | agree |
| `space_net_area` (#19920, m²) | 65.3 | 65.3 | agree |
| `space_net_area` (#20020, m²) | 66.0 | 66.0 | agree |
| `space_net_area` (#20123, m²) | 10.4 | 10.4 | agree |
| `space_net_area` (#20224, m²) | 65.3 | 65.3 | agree |
| `space_net_area` (#20325, m²) | 67.6 | 67.6 | agree |
| `space_net_area` (#20455, m²) | 89.4 | 89.4 | agree |
| `space_net_area` (#20556, m²) | 10.4 | 10.4 | agree |
| `space_net_area` (#20676, m²) | 19.7 | 19.7 | agree |
| `space_net_area` (#20790, m²) | 65.9 | 65.9 | agree |
| `space_net_area` (#20890, m²) | 1.7 | 1.7 | agree |
| `space_net_area` (#20983, m²) | 3.3 | 3.3 | agree |
| `space_net_area` (#21081, m²) | 16.4 | 16.4 | agree |
| `space_net_area` (#21180, m²) | 7.6 | 7.6 | agree |
| `space_net_area` (#21280, m²) | 5.1 | 5.1 | agree |
| `space_net_area` (#21378, m²) | 11.0 | 11.0 | agree |
| `space_net_area` (#21497, m²) | 37.0 | 37.0 | agree |
| `space_net_area` (#21615, m²) | 75.4 | 75.4 | agree |
| `space_net_area` (#21715, m²) | 19.5 | 19.5 | agree |
| `space_net_area` (#21815, m²) | 17.2 | 17.2 | agree |
| `space_net_area` (#21942, m²) | 17.4 | 17.4 | agree |
| `space_net_area` (#22040, m²) | 1.7 | 1.7 | agree |
| `space_net_area` (#22151, m²) | 8.1 | 8.1 | agree |
| `space_net_area` (#22251, m²) | 10.4 | 10.4 | agree |
| `space_net_area` (#22355, m²) | 5.2 | 5.2 | agree |
| `space_net_area` (#22453, m²) | 10.5 | 10.5 | agree |
| `space_net_area` (#22557, m²) | 10.2 | 10.2 | agree |
| `space_net_area` (#22680, m²) | 29.7 | 29.7 | agree |
| `space_net_area` (#22799, m²) | 3.5 | 3.5 | agree |
| `space_net_area` (#22899, m²) | 9.9 | 9.9 | agree |
| `space_net_area` (#22999, m²) | 9.9 | 9.9 | agree |
| `space_net_area` (#23098, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#23197, m²) | 9.9 | 9.9 | agree |
| `space_net_area` (#23297, m²) | 22.2 | 22.2 | agree |
| `space_net_area` (#23396, m²) | 1.6 | 1.6 | agree |
| `space_net_area` (#23493, m²) | 1.6 | 1.6 | agree |
| `space_net_area` (#23591, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#23687, m²) | 1.5 | 1.5 | agree |
| `space_net_area` (#23784, m²) | 1.3 | 1.3 | agree |
| `space_net_area` (#24054, m²) | 22.2 | 22.2 | agree |
| `space_net_area` (#24309, m²) | 22.2 | 22.2 | agree |
| `space_net_area` (#24409, m²) | 22.2 | 22.2 | agree |
| `space_net_area` (#24529, m²) | 22.1 | 22.1 | agree |
| `space_net_area` (#24742, m²) | 22.2 | 22.2 | agree |
| `space_net_area` (#24918, m²) | 22.1 | 22.1 | agree |
| `space_net_area` (#25209, m²) | 22.6 | 22.6 | agree |
| `space_net_area` (#25307, m²) | 9.9 | 9.9 | agree |
| `space_net_area` (#25626, m²) | 78.0 | 78.0 | agree |
| `space_net_area` (#25842, m²) | 19.3 | 19.3 | agree |
| `space_net_area` (#25943, m²) | 6.3 | 6.3 | agree |
| `space_net_area` (#26060, m²) | 13.4 | 13.4 | agree |
| `space_net_area` (#26254, m²) | 7.7 | 7.7 | agree |
| `space_net_area` (#26365, m²) | 48.2 | 48.2 | agree |
| `space_net_area` (#26464, m²) | 3.5 | 3.5 | agree |
| `space_net_area` (#26789, m²) | 41.4 | 41.4 | agree |
| `space_net_area` (#26885, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#27013, m²) | 46.8 | 46.8 | agree |
| `space_net_area` (#27112, m²) | 2.2 | 2.2 | agree |
| `space_net_area` (#27210, m²) | 3.5 | 3.5 | agree |
| `space_net_area` (#27335, m²) | 78.0 | 78.0 | agree |
| `space_net_area` (#27433, m²) | 3.3 | 3.3 | agree |
| `space_net_area` (#27561, m²) | 35.3 | 35.3 | agree |
| `space_net_area` (#27690, m²) | 37.7 | 37.7 | agree |
| `space_net_area` (#27787, m²) | 2.2 | 2.2 | agree |
| `space_net_area` (#27884, m²) | 3.4 | 3.4 | agree |
| `space_net_area` (#27983, m²) | 3.6 | 3.6 | agree |
| `space_net_area` (#28095, m²) | 48.1 | 48.1 | agree |
| `space_net_area` (#28239, m²) | 44.7 | 44.7 | agree |
| `space_net_area` (#28351, m²) | 12.4 | 12.4 | agree |
| `space_net_area` (#28449, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#28569, m²) | 30.2 | 30.2 | agree |
| `space_net_area` (#28667, m²) | 8.4 | 8.4 | agree |
| `space_net_area` (#28788, m²) | 6.4 | 6.4 | agree |
| `space_net_area` (#28887, m²) | 9.1 | 9.1 | agree |
| `space_net_area` (#28986, m²) | 5.8 | 5.8 | agree |
| `space_net_area` (#29101, m²) | 3.4 | 3.4 | agree |
| `space_net_area` (#29232, m²) | 3066.5 | 3066.5 | agree |
| `space_net_area` (#29313, m²) | 3.5 | 3.5 | agree |
| `space_net_area` (#29413, m²) | 1.7 | 1.7 | agree |
| `space_net_area` (#29525, m²) | 3.4 | 3.4 | agree |
| `space_net_area` (#29627, m²) | 4.6 | 4.6 | agree |
| `space_net_area` (#29753, m²) | 40.6 | 40.6 | agree |
| `space_net_area` (#29868, m²) | 15.0 | 15.0 | agree |
| `space_net_area` (#29966, m²) | 1.5 | 1.5 | agree |
| `space_net_area` (#30065, m²) | 1.3 | 1.3 | agree |
| `space_net_area` (#30161, m²) | 1.3 | 1.3 | agree |
| `space_net_area` (#30258, m²) | 1.7 | 1.7 | agree |
| `space_net_area` (#30357, m²) | 1.7 | 1.7 | agree |
| `space_net_area` (#30457, m²) | 1.5 | 1.5 | agree |
| `space_net_area` (#30552, m²) | 1.3 | 1.3 | agree |
| `space_net_area` (#30648, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#30759, m²) | 1.5 | 1.5 | agree |
| `space_net_area` (#30857, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#30955, m²) | 3.9 | 3.9 | agree |
| `space_net_area` (#31075, m²) | 19.7 | 19.7 | agree |
| `space_net_area` (#31188, m²) | 158.0 | 158.0 | agree |
| `space_net_area` (#31526, m²) | 63.9 | 63.9 | agree |
| `space_net_area` (#31622, m²) | 7.2 | 7.2 | agree |
| `space_net_area` (#31721, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#31820, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#31919, m²) | 3.9 | 3.9 | agree |
| `space_net_area` (#32264, m²) | 53.8 | 53.8 | agree |
| `space_net_area` (#32557, m²) | 24.0 | 24.0 | agree |
| `space_net_area` (#32656, m²) | 1.8 | 1.8 | agree |
| `space_net_area` (#32755, m²) | 26.0 | 26.0 | agree |
| `space_net_area` (#32854, m²) | 3.2 | 3.2 | agree |
| `space_net_area` (#32954, m²) | 57.6 | 57.6 | agree |
| `space_net_area` (#33122, m²) | 5.2 | 5.2 | agree |
| `space_net_area` (#33357, m²) | 22.6 | 22.6 | agree |
| `space_net_area` (#33456, m²) | 1.8 | 1.8 | agree |
| `space_net_area` (#33555, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#33656, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#34122, m²) | 38.3 | 38.3 | agree |
| `space_net_area` (#34221, m²) | 26.7 | 26.7 | agree |
| `space_net_area` (#34552, m²) | 45.0 | 45.0 | agree |
| `space_net_area` (#34650, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#34750, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#34958, m²) | 14.8 | 14.8 | agree |
| `space_net_area` (#35231, m²) | 36.9 | 36.9 | agree |
| `space_net_area` (#35330, m²) | 2.9 | 2.9 | agree |
| `space_net_area` (#35607, m²) | 178.1 | 178.1 | agree |
| `space_net_area` (#35704, m²) | 9.5 | 9.5 | agree |
| `space_net_area` (#35805, m²) | 3.9 | 3.9 | agree |
| `space_net_area` (#35899, m²) | 1.4 | 1.4 | agree |
| `space_net_area` (#35993, m²) | 1.6 | 1.6 | agree |
| `space_net_area` (#36088, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#36213, m²) | 14.7 | 14.7 | agree |
| `space_net_area` (#36313, m²) | 1.3 | 1.3 | agree |
| `space_net_area` (#36407, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#36508, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#36608, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#36708, m²) | 2.0 | 2.0 | agree |
| `space_net_area` (#36969, m²) | 48.6 | 48.6 | agree |
| `space_net_area` (#37069, m²) | 36.9 | 36.9 | agree |
| `space_net_area` (#37481, m²) | 51.7 | 51.8 | agree |
| `space_net_area` (#37664, m²) | 6.5 | 6.5 | agree |
| `space_net_area` (#37837, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#37935, m²) | 2.1 | 2.1 | agree |
| `space_net_area` (#38035, m²) | 2.1 | 2.1 | agree |
| `space_net_area` (#38135, m²) | 4.2 | 4.2 | agree |
| `space_net_area` (#38229, m²) | 20.5 | 20.5 | agree |
| `space_net_area` (#38328, m²) | 1.4 | 1.4 | agree |
| `space_net_area` (#38429, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#38542, m²) | 2.2 | 2.2 | agree |
| `space_net_area` (#38642, m²) | 9.6 | 9.6 | agree |
| `space_net_area` (#38800, m²) | 2.1 | 2.1 | agree |
| `space_net_area` (#38958, m²) | 2.1 | 2.1 | agree |
| `space_net_area` (#39056, m²) | 22.8 | 22.8 | agree |
| `space_net_area` (#39155, m²) | 1.3 | 1.3 | agree |
| `space_net_area` (#39282, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#39383, m²) | 3.9 | 3.9 | agree |
| `space_net_area` (#39537, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#39712, m²) | 2.2 | 2.2 | agree |
| `space_net_area` (#39869, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#39982, m²) | 3.4 | 3.4 | agree |
| `space_net_area` (#40080, m²) | 2.8 | 2.8 | agree |
| `space_net_area` (#40178, m²) | 2.8 | 2.8 | agree |
| `space_net_area` (#40272, m²) | 2.8 | 2.8 | agree |
| `space_net_area` (#40366, m²) | 22.8 | 22.8 | agree |
| `space_net_area` (#40487, m²) | 2.2 | 2.2 | agree |
| `space_net_area` (#40664, m²) | 3.0 | 3.0 | agree |
| `space_net_area` (#40757, m²) | 10.8 | 10.8 | agree |
| `space_net_area` (#40858, m²) | 0.9 | 0.9 | agree |
| `space_net_area` (#40952, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#41105, m²) | 16.1 | 16.1 | agree |
| `space_net_area` (#41247, m²) | 19.0 | 19.0 | agree |
| `space_net_area` (#41352, m²) | 31.1 | 31.1 | agree |
| `space_net_area` (#41465, m²) | 488.9 | 488.9 | agree |
| `space_net_area` (#41570, m²) | 3023.1 | 3023.1 | agree |
| `space_net_area` (#41687, m²) | 2777.7 | 2777.7 | agree |
| `space_net_area` (#41758, m²) | 224.9 | 224.9 | agree |
| `space_net_area` (#41814, m²) | 1175.0 | 1175.0 | agree |
| `space_net_area` (#41874, m²) | 1.0 | 1.0 | agree |
| `space_net_area` (#41967, m²) | 3.1 | 3.1 | agree |
| `space_net_area` (#42064, m²) | 46.2 | 46.2 | agree |
| `space_net_area` (#42155, m²) | 15.1 | 15.1 | agree |
| `space_net_area` (#42255, m²) | 15.9 | 15.9 | agree |
| `space_net_area` (#42369, m²) | 102.4 | 102.4 | agree |
| `space_net_area` (#42426, m²) | 2.7 | 2.7 | agree |
| `space_net_area` (#42485, m²) | 96.4 | 96.4 | agree |
| `space_net_area` (#42541, m²) | 7.5 | 7.5 | agree |
| `space_net_area` (#42599, m²) | 93.4 | 93.4 | agree |
| `space_net_area` (#42657, m²) | 60.2 | 60.2 | agree |
| `space_net_area` (#42714, m²) | 21.9 | 21.9 | agree |
| `space_net_area` (#42779, m²) | 38.4 | 38.4 | agree |
| `space_net_area` (#42836, m²) | 8.7 | 8.7 | agree |
| `space_net_area` (#42895, m²) | 2.4 | 2.4 | agree |
| `space_net_area` (#42981, m²) | 210.2 | 210.2 | agree |
| `space_net_area` (#43042, m²) | 6.5 | 6.5 | agree |
| `space_net_area` (#43208, m²) | 18.7 | 18.7 | agree |
| `space_net_area` (#43299, m²) | 46.5 | 46.5 | agree |
| `space_net_area` (#43388, m²) | 2.6 | 2.6 | agree |
| `space_net_area` (#43485, m²) | 4.3 | 4.3 | agree |
| `space_net_area` (#43583, m²) | 7.8 | 7.8 | agree |
| `space_net_area` (#43677, m²) | 67.8 | 67.8 | agree |
| `space_net_area` (#43735, m²) | 75.3 | 75.3 | agree |

## `Ifc4_Revit_ARC.ifc`

Wall time 35.76 s. Peak RSS 2,271.2 MiB. IFC schema `IFC4`.

Empty top-level passport fields include `map_conversions`, `projected_crs`, `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`, `zones`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.Addresses` (1/1)
- `actors[].attributes.Identification` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses[].attributes.Description` (1/1)
- `buildings[].addresses[].attributes.InternalLocation` (1/1)
- `buildings[].addresses[].attributes.PostalBox` (1/1)
- `buildings[].addresses[].attributes.PostalCode` (1/1)
- `buildings[].addresses[].attributes.Purpose` (1/1)
- `buildings[].addresses[].attributes.Town` (1/1)
- `buildings[].addresses[].attributes.UserDefinedPurpose` (1/1)
- `buildings[].attributes.Description` (1/1)
- `buildings[].attributes.ElevationOfRefHeight` (1/1)
- `buildings[].attributes.ElevationOfTerrain` (1/1)
- `buildings[].attributes.ObjectType` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets[].attributes.Description` (1/1)
- `buildings[].property_sets[].members[].attributes.Description` (3/3)
- `buildings[].property_sets[].members[].attributes.Unit` (3/3)
- `buildings[].quantity_sets` (1/1)
- `buildings[].storeys[].addresses` (6/6)
- `buildings[].storeys[].attributes.Description` (6/6)
- `buildings[].storeys[].attributes.Representation` (6/6)
- `buildings[].storeys[].property_sets[].attributes.Description` (6/6)
- `buildings[].storeys[].property_sets[].members[].attributes.Description` (12/12)
- `buildings[].storeys[].property_sets[].members[].attributes.Unit` (12/12)
- `buildings[].storeys[].quantity_sets` (6/6)
- `classifications[].attributes.Description` (1/1)
- `classifications[].attributes.EditionDate` (1/1)
- `classifications[].attributes.Location` (1/1)
- `classifications[].attributes.ReferenceTokens` (1/1)
- `organisations[].attributes.Addresses` (2/2)
- `organisations[].attributes.Description` (2/2)
- `organisations[].attributes.Identification` (2/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.LastModifiedDate` (1/1)
- `owner_histories[].attributes.LastModifyingApplication` (1/1)
- `owner_histories[].attributes.LastModifyingUser` (1/1)
- `owner_histories[].attributes.State` (1/1)
- `projects[].attributes.Description` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `sites[].addresses` (4/4)
- `sites[].attributes.CompositionType` (3/4)
- `sites[].attributes.Description` (4/4)
- `sites[].attributes.LandTitleNumber` (4/4)
- `sites[].attributes.LongName` (4/4)
- `sites[].attributes.ObjectType` (1/4)
- `sites[].attributes.RefElevation` (3/4)
- `sites[].attributes.RefLatitude` (3/4)
- `sites[].attributes.RefLongitude` (3/4)
- `sites[].attributes.SiteAddress` (4/4)
- `sites[].property_sets[].attributes.Description` (5/5)
- `sites[].property_sets[].members[].attributes.Description` (5/5)
- `sites[].property_sets[].members[].attributes.Unit` (5/5)
- `sites[].quantity_sets` (4/4)
- `systems[].attributes.Description` (1/1)
- `systems[].attributes.ObjectType` (1/1)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#138) | 4.0 | 6.0 | differ |
| `height` (#138, m) | 17.2 | — | not declared |
| `footprint` (#138, m²) | 636.1 | — | not declared |
| `gross_area` (#138, m²) | 661.8 | — | not declared |
| `net_area` (#138, m²) | — | — | not measurable |
| `volume` (#138, m³) | 5352.8 | — | not declared |
| `storey_gross_area` (#153, m²) | 3.6 | — | not declared |
| `elevation` (#153, m) | -1.1 | -0.8 | differ |
| `storey_gross_area` (#159, m²) | 92.2 | — | not declared |
| `elevation` (#159, m) | -0.6 | -0.6 | agree |
| `storey_gross_area` (#163, m²) | 287.3 | — | not declared |
| `elevation` (#163, m) | -1.5 | 0.0 | differ |
| `storey_gross_area` (#169, m²) | — | — | not measurable |
| `elevation` (#169, m) | 2.5 | 2.7 | differ |
| `storey_gross_area` (#175, m²) | 278.7 | — | not declared |
| `elevation` (#175, m) | 2.6 | 3.0 | differ |
| `storey_gross_area` (#181, m²) | — | — | not measurable |
| `elevation` (#181, m) | — | 6.0 | not measurable |

## `S_Office_Integrated Design Archi.ifc`

Wall time 116.90 s. Peak RSS 355.4 MiB. IFC schema `IFC2X3`.

Empty top-level passport fields include `map_conversions`, `projected_crs`, `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`, `zones`, `systems`.

The CLI returned JSON with missing-geometry warnings for 15 `IfcCovering`, 40 `IfcWall`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.GivenName` (1/1)
- `actors[].attributes.Id` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses[].attributes.Description` (1/1)
- `buildings[].addresses[].attributes.InternalLocation` (1/1)
- `buildings[].addresses[].attributes.PostalBox` (1/1)
- `buildings[].addresses[].attributes.Purpose` (1/1)
- `buildings[].addresses[].attributes.Region` (1/1)
- `buildings[].addresses[].attributes.UserDefinedPurpose` (1/1)
- `buildings[].attributes.ElevationOfRefHeight` (1/1)
- `buildings[].attributes.ElevationOfTerrain` (1/1)
- `buildings[].attributes.LongName` (1/1)
- `buildings[].attributes.ObjectType` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets` (1/1)
- `buildings[].quantity_sets` (1/1)
- `buildings[].storeys[].addresses` (7/7)
- `buildings[].storeys[].attributes.Description` (7/7)
- `buildings[].storeys[].attributes.LongName` (7/7)
- `buildings[].storeys[].attributes.ObjectType` (7/7)
- `buildings[].storeys[].attributes.Representation` (7/7)
- `buildings[].storeys[].property_sets` (7/7)
- `buildings[].storeys[].quantity_sets` (7/7)
- `classifications[].attributes.EditionDate` (1/1)
- `organisations[].attributes.Addresses` (1/2)
- `organisations[].attributes.Description` (1/2)
- `organisations[].attributes.Id` (1/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.LastModifiedDate` (1/1)
- `owner_histories[].attributes.LastModifyingApplication` (1/1)
- `owner_histories[].attributes.LastModifyingUser` (1/1)
- `owner_histories[].attributes.State` (1/1)
- `projects[].attributes.LongName` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `sites[].addresses[].attributes.Description` (1/1)
- `sites[].addresses[].attributes.InternalLocation` (1/1)
- `sites[].addresses[].attributes.PostalBox` (1/1)
- `sites[].addresses[].attributes.Purpose` (1/1)
- `sites[].addresses[].attributes.Region` (1/1)
- `sites[].addresses[].attributes.UserDefinedPurpose` (1/1)
- `sites[].attributes.Description` (1/1)
- `sites[].attributes.LandTitleNumber` (1/1)
- `sites[].attributes.LongName` (1/1)
- `sites[].attributes.ObjectType` (1/1)
- `sites[].attributes.Representation` (1/1)
- `sites[].property_sets` (1/1)
- `sites[].quantity_sets` (1/1)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#128) | 5.0 | — | not declared |
| `height` (#128, m) | 17.2 | — | not declared |
| `footprint` (#128, m²) | 659.8 | — | not declared |
| `gross_area` (#128, m²) | — | — | not measurable |
| `net_area` (#128, m²) | — | — | not measurable |
| `volume` (#128, m³) | 7207.0 | — | not declared |
| `volume_above` (#128, m³) | 6530.8 | — | not declared |
| `volume_below` (#128, m³) | 676.1 | — | not declared |
| `useful_area` (#128, m²) | — | — | not measurable |
| `design_area` (#128, m²) | — | — | not measurable |
| `storey_gross_area` (#143, m²) | 3.0 | — | not declared |
| `elevation` (#143, m) | -5.1 | -7.9 | differ |
| `storey_gross_area` (#1009, m²) | 150.1 | — | not declared |
| `elevation` (#1009, m) | -3.6 | -3.6 | agree |
| `storey_gross_area` (#14170, m²) | — | — | not measurable |
| `elevation` (#14170, m) | 0.0 | 0.0 | agree |
| `storey_gross_area` (#495903, m²) | — | — | not measurable |
| `elevation` (#495903, m) | 4.3 | 4.3 | agree |
| `storey_gross_area` (#802576, m²) | — | — | not measurable |
| `elevation` (#802576, m) | 8.6 | 8.6 | agree |
| `storey_gross_area` (#911854, m²) | — | — | not measurable |
| `elevation` (#911854, m) | 12.9 | 12.9 | agree |
| `storey_gross_area` (#1001482, m²) | — | — | not measurable |
| `elevation` (#1001482, m) | 17.2 | 17.0 | differ |

## `bimcollab/01_BIMcollab_Example_ARC.ifc`

Wall time 33.59 s. Peak RSS 392.5 MiB. IFC schema `IFC2X3`.

Empty top-level passport fields include `map_conversions`, `projected_crs`, `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`, `systems`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.GivenName` (1/1)
- `actors[].attributes.Id` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses` (1/1)
- `buildings[].attributes.BuildingAddress` (1/1)
- `buildings[].attributes.Description` (1/1)
- `buildings[].attributes.ElevationOfRefHeight` (1/1)
- `buildings[].attributes.LongName` (1/1)
- `buildings[].attributes.ObjectType` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets` (1/1)
- `buildings[].quantity_sets[].attributes.Description` (1/1)
- `buildings[].quantity_sets[].members[].attributes.Description` (1/1)
- `buildings[].quantity_sets[].members[].attributes.Unit` (1/1)
- `buildings[].storeys[].addresses` (5/5)
- `buildings[].storeys[].attributes.Description` (5/5)
- `buildings[].storeys[].attributes.ObjectType` (5/5)
- `buildings[].storeys[].attributes.Representation` (5/5)
- `buildings[].storeys[].property_sets[].attributes.Description` (5/5)
- `buildings[].storeys[].property_sets[].members[].attributes.Description` (6/6)
- `buildings[].storeys[].property_sets[].members[].attributes.Unit` (6/6)
- `buildings[].storeys[].quantity_sets[].attributes.Description` (5/5)
- `buildings[].storeys[].quantity_sets[].members[].attributes.Description` (20/20)
- `buildings[].storeys[].quantity_sets[].members[].attributes.Unit` (20/20)
- `classifications[].attributes.Edition` (1/3)
- `classifications[].attributes.EditionDate` (1/3)
- `classifications[].attributes.Source` (1/3)
- `organisations[].attributes.Addresses` (1/2)
- `organisations[].attributes.Description` (1/2)
- `organisations[].attributes.Id` (1/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.LastModifiedDate` (1/1)
- `owner_histories[].attributes.LastModifyingApplication` (1/1)
- `owner_histories[].attributes.LastModifyingUser` (1/1)
- `owner_histories[].attributes.State` (1/1)
- `projects[].attributes.Description` (1/1)
- `projects[].attributes.LongName` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `projects[].attributes.Phase` (1/1)
- `sites[].addresses` (1/1)
- `sites[].attributes.Description` (1/1)
- `sites[].attributes.LandTitleNumber` (1/1)
- `sites[].attributes.LongName` (1/1)
- `sites[].attributes.ObjectType` (1/1)
- `sites[].attributes.SiteAddress` (1/1)
- `sites[].property_sets[].attributes.Description` (1/1)
- `sites[].property_sets[].members[].attributes.Description` (1/1)
- `sites[].property_sets[].members[].attributes.Unit` (1/1)
- `sites[].quantity_sets[].attributes.Description` (1/1)
- `sites[].quantity_sets[].members[].attributes.Description` (2/2)
- `sites[].quantity_sets[].members[].attributes.Unit` (2/2)
- `zones[].attributes.Description` (2/2)
- `zones[].attributes.ObjectType` (2/2)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#89787) | 4.0 | — | not declared |
| `height` (#89787, m) | 14.2 | — | not declared |
| `footprint` (#89787, m²) | 622.2 | — | not declared |
| `gross_area` (#89787, m²) | 1258.5 | 1603.9 | differ |
| `net_area` (#89787, m²) | 1456.9 | — | not declared |
| `volume` (#89787, m³) | 5548.8 | — | not declared |
| `storey_gross_area` (#13844, m²) | 613.5 | 652.7 | differ |
| `elevation` (#13844, m) | 0.0 | 0.0 | agree |
| `storey_gross_area` (#13845, m²) | 433.0 | 552.8 | differ |
| `elevation` (#13845, m) | 3.5 | 3.5 | agree |
| `storey_gross_area` (#13846, m²) | 211.9 | 398.3 | differ |
| `elevation` (#13846, m) | 7.0 | 7.0 | agree |
| `storey_gross_area` (#41726, m²) | — | 0.0 | not measurable |
| `elevation` (#41726, m) | — | -0.8 | not measurable |
| `storey_gross_area` (#41727, m²) | — | 0.0 | not measurable |
| `elevation` (#41727, m) | 10.7 | 10.5 | differ |
| `space_net_area` (#78, m²) | 93.0 | 92.8 | differ |
| `space_net_area` (#79, m²) | 28.1 | 28.1 | agree |
| `space_net_area` (#80, m²) | 73.2 | 73.2 | agree |
| `space_net_area` (#85, m²) | 26.7 | 27.2 | differ |
| `space_net_area` (#115, m²) | 177.1 | 177.1 | agree |
| `space_net_area` (#147, m²) | 102.3 | 102.3 | agree |
| `space_net_area` (#170, m²) | 6.4 | 6.4 | agree |
| `space_net_area` (#171, m²) | 6.4 | 6.4 | agree |
| `space_net_area` (#198, m²) | 12.0 | 11.6 | differ |
| `space_net_area` (#199, m²) | 22.0 | 22.0 | agree |
| `space_net_area` (#200, m²) | 51.3 | 51.3 | agree |
| `space_net_area` (#201, m²) | 23.3 | 23.3 | agree |
| `space_net_area` (#202, m²) | 23.3 | 23.3 | agree |
| `space_net_area` (#208, m²) | 22.0 | 22.0 | agree |
| `space_net_area` (#209, m²) | 61.8 | 61.8 | agree |
| `space_net_area` (#213, m²) | 60.3 | 60.3 | agree |
| `space_net_area` (#214, m²) | 22.9 | 22.9 | agree |
| `space_net_area` (#230, m²) | 18.1 | 18.1 | agree |
| `space_net_area` (#231, m²) | 23.3 | 23.3 | agree |
| `space_net_area` (#232, m²) | 22.9 | 22.9 | agree |
| `space_net_area` (#233, m²) | 23.3 | 23.3 | agree |
| `space_net_area` (#234, m²) | 83.3 | 83.3 | agree |
| `space_net_area` (#235, m²) | 11.5 | 11.5 | agree |
| `space_net_area` (#245, m²) | 14.9 | 14.9 | agree |
| `space_net_area` (#246, m²) | 10.0 | 10.0 | agree |
| `space_net_area` (#258, m²) | 18.4 | 18.4 | agree |
| `space_net_area` (#266, m²) | 11.5 | 11.5 | agree |
| `space_net_area` (#267, m²) | 17.3 | 17.3 | agree |
| `space_net_area` (#546, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#547, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#548, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#549, m²) | 18.4 | 18.4 | agree |
| `space_net_area` (#550, m²) | 10.0 | 10.0 | agree |
| `space_net_area` (#578, m²) | 8.4 | 8.4 | agree |
| `space_net_area` (#579, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#580, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#581, m²) | 8.4 | 8.4 | agree |
| `space_net_area` (#582, m²) | 20.1 | 20.1 | agree |
| `space_net_area` (#583, m²) | 120.4 | 120.4 | agree |
| `space_net_area` (#623, m²) | 2.3 | 2.3 | agree |
| `space_net_area` (#624, m²) | 4.2 | 4.2 | agree |
| `space_net_area` (#625, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#626, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#627, m²) | 1.2 | 1.2 | agree |
| `space_net_area` (#628, m²) | 10.7 | 10.7 | agree |
| `space_net_area` (#652, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#653, m²) | 1.9 | 1.9 | agree |
| `space_net_area` (#766, m²) | 5.4 | 5.4 | agree |
| `space_net_area` (#840, m²) | 4.3 | 4.3 | agree |
| `space_net_area` (#1231, m²) | 2.3 | 2.3 | agree |
| `space_net_area` (#1232, m²) | 160.6 | 83.3 | differ |

## `digitalhub/arc.ifc`

Wall time 30.53 s. Peak RSS 429.7 MiB. IFC schema `IFC4`.

Empty top-level passport fields include `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`, `zones`, `systems`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.Addresses` (1/1)
- `actors[].attributes.FamilyName` (1/1)
- `actors[].attributes.Identification` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses[].attributes.Description` (1/1)
- `buildings[].addresses[].attributes.InternalLocation` (1/1)
- `buildings[].addresses[].attributes.PostalBox` (1/1)
- `buildings[].addresses[].attributes.Purpose` (1/1)
- `buildings[].addresses[].attributes.UserDefinedPurpose` (1/1)
- `buildings[].attributes.Description` (1/1)
- `buildings[].attributes.ElevationOfRefHeight` (1/1)
- `buildings[].attributes.ElevationOfTerrain` (1/1)
- `buildings[].attributes.ObjectType` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets[].attributes.Description` (1/1)
- `buildings[].property_sets[].members[].attributes.Description` (3/3)
- `buildings[].property_sets[].members[].attributes.Unit` (3/3)
- `buildings[].quantity_sets` (1/1)
- `buildings[].storeys[].addresses` (3/3)
- `buildings[].storeys[].attributes.Description` (3/3)
- `buildings[].storeys[].attributes.Representation` (3/3)
- `buildings[].storeys[].property_sets[].attributes.Description` (3/3)
- `buildings[].storeys[].property_sets[].members[].attributes.Description` (6/6)
- `buildings[].storeys[].property_sets[].members[].attributes.Unit` (6/6)
- `buildings[].storeys[].quantity_sets` (3/3)
- `classifications[].attributes.Description` (1/1)
- `classifications[].attributes.EditionDate` (1/1)
- `classifications[].attributes.Location` (1/1)
- `classifications[].attributes.ReferenceTokens` (1/1)
- `map_conversions[].attributes.Scale` (1/1)
- `organisations[].attributes.Addresses` (2/2)
- `organisations[].attributes.Description` (2/2)
- `organisations[].attributes.Identification` (2/2)
- `organisations[].attributes.Name` (1/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.LastModifiedDate` (1/1)
- `owner_histories[].attributes.LastModifyingApplication` (1/1)
- `owner_histories[].attributes.LastModifyingUser` (1/1)
- `owner_histories[].attributes.State` (1/1)
- `projected_crs[].attributes.Description` (1/1)
- `projected_crs[].attributes.GeodeticDatum` (1/1)
- `projected_crs[].attributes.MapProjection` (1/1)
- `projected_crs[].attributes.MapUnit` (1/1)
- `projected_crs[].attributes.MapZone` (1/1)
- `projected_crs[].attributes.VerticalDatum` (1/1)
- `projects[].attributes.Description` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `sites[].addresses` (1/1)
- `sites[].attributes.Description` (1/1)
- `sites[].attributes.LandTitleNumber` (1/1)
- `sites[].attributes.LongName` (1/1)
- `sites[].attributes.ObjectType` (1/1)
- `sites[].attributes.Representation` (1/1)
- `sites[].attributes.SiteAddress` (1/1)
- `sites[].property_sets[].attributes.Description` (1/1)
- `sites[].property_sets[].members[].attributes.Description` (1/1)
- `sites[].property_sets[].members[].attributes.Unit` (1/1)
- `sites[].quantity_sets` (1/1)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#142) | 2.0 | 3.0 | differ |
| `height` (#142, m) | 10.1 | — | not declared |
| `footprint` (#142, m²) | 2964.2 | — | not declared |
| `gross_area` (#142, m²) | 5396.0 | — | not declared |
| `net_area` (#142, m²) | 2842.1 | — | not declared |
| `volume` (#142, m³) | 22988.6 | — | not declared |
| `storey_gross_area` (#157, m²) | 1265.5 | — | not declared |
| `elevation` (#157, m) | -3.7 | -3.4 | differ |
| `storey_gross_area` (#163, m²) | 2911.2 | — | not declared |
| `elevation` (#163, m) | -0.2 | -0.2 | differ |
| `storey_gross_area` (#169, m²) | 1219.4 | — | not declared |
| `elevation` (#169, m) | 3.8 | 3.8 | agree |
| `space_net_area` (#680, m²) | 19.6 | 19.6 | agree |
| `space_net_area` (#829, m²) | 4.0 | 4.0 | agree |
| `space_net_area` (#951, m²) | 4.5 | 4.5 | agree |
| `space_net_area` (#1068, m²) | 7.9 | 7.9 | agree |
| `space_net_area` (#1297, m²) | 19.6 | 19.6 | agree |
| `space_net_area` (#1412, m²) | 4.5 | 4.5 | agree |
| `space_net_area` (#1531, m²) | 5.2 | 5.2 | agree |
| `space_net_area` (#1649, m²) | 4.0 | 4.0 | agree |
| `space_net_area` (#1766, m²) | 7.9 | 7.9 | agree |
| `space_net_area` (#1883, m²) | 36.9 | 36.9 | agree |
| `space_net_area` (#2000, m²) | 37.2 | 37.2 | agree |
| `space_net_area` (#2117, m²) | 37.2 | 37.2 | agree |
| `space_net_area` (#2234, m²) | 113.2 | 113.2 | agree |
| `space_net_area` (#2351, m²) | 37.2 | 37.2 | agree |
| `space_net_area` (#2468, m²) | 36.9 | 36.9 | agree |
| `space_net_area` (#2585, m²) | 37.2 | 37.2 | agree |
| `space_net_area` (#2705, m²) | 74.1 | 74.1 | agree |
| `space_net_area` (#2822, m²) | 76.5 | 76.5 | agree |
| `space_net_area` (#2940, m²) | 114.5 | 114.5 | agree |
| `space_net_area` (#3059, m²) | 35.9 | 35.9 | agree |
| `space_net_area` (#3648, m²) | 383.6 | 383.6 | agree |
| `space_net_area` (#3782, m²) | 14.2 | 14.2 | agree |
| `space_net_area` (#3910, m²) | 13.0 | 13.0 | agree |
| `space_net_area` (#4038, m²) | 13.0 | 13.0 | agree |
| `space_net_area` (#4173, m²) | 14.1 | 14.1 | agree |
| `space_net_area` (#4366, m²) | 19.8 | 19.8 | agree |
| `space_net_area` (#4490, m²) | 206.4 | 206.4 | agree |
| `space_net_area` (#4679, m²) | 19.8 | 19.8 | agree |
| `space_net_area` (#4794, m²) | 26.5 | 26.5 | agree |
| `space_net_area` (#4909, m²) | 26.5 | 26.5 | agree |
| `space_net_area` (#5024, m²) | 54.0 | 54.0 | agree |
| `space_net_area` (#5139, m²) | 26.5 | 26.5 | agree |
| `space_net_area` (#5255, m²) | 26.5 | 26.5 | agree |
| `space_net_area` (#5370, m²) | 26.5 | 26.5 | agree |
| `space_net_area` (#5485, m²) | 10.3 | 10.3 | agree |
| `space_net_area` (#5607, m²) | 105.0 | 105.0 | agree |
| `space_net_area` (#5722, m²) | 10.3 | 10.3 | agree |
| `space_net_area` (#5888, m²) | 19.6 | 19.6 | agree |
| `space_net_area` (#6026, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#6160, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#6275, m²) | 21.3 | 21.3 | agree |
| `space_net_area` (#6391, m²) | 37.4 | 37.4 | agree |
| `space_net_area` (#6506, m²) | 37.7 | 37.7 | agree |
| `space_net_area` (#6621, m²) | 37.7 | 37.7 | agree |
| `space_net_area` (#6736, m²) | 76.2 | 76.2 | agree |
| `space_net_area` (#6851, m²) | 37.7 | 37.7 | agree |
| `space_net_area` (#6967, m²) | 37.5 | 37.5 | agree |
| `space_net_area` (#7082, m²) | 37.6 | 37.6 | agree |
| `space_net_area` (#7198, m²) | 36.7 | 36.7 | agree |
| `space_net_area` (#7313, m²) | 37.0 | 37.0 | agree |
| `space_net_area` (#7428, m²) | 37.0 | 37.0 | agree |
| `space_net_area` (#7543, m²) | 112.6 | 112.6 | agree |
| `space_net_area` (#7658, m²) | 21.9 | 21.9 | agree |
| `space_net_area` (#7773, m²) | 37.0 | 37.0 | agree |
| `space_net_area` (#7889, m²) | 36.7 | 36.7 | agree |
| `space_net_area` (#8004, m²) | 21.3 | 21.3 | agree |
| `space_net_area` (#8119, m²) | 21.9 | 21.9 | agree |
| `space_net_area` (#8234, m²) | 38.0 | 38.0 | agree |
| `space_net_area` (#8913, m²) | 286.7 | 286.7 | agree |
| `space_net_area` (#9029, m²) | 38.7 | 38.7 | agree |
| `space_net_area` (#9194, m²) | 19.6 | 19.6 | agree |
| `space_net_area` (#9332, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#9466, m²) | 9.8 | 9.8 | agree |
| `space_net_area` (#9583, m²) | 5.2 | 5.2 | agree |

## `infra43/Building-Architecture.ifc`

Wall time 1.82 s. Peak RSS 188.3 MiB. IFC schema `IFC4X3_ADD2`.

Empty top-level passport fields include `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.Addresses` (1/1)
- `actors[].attributes.GivenName` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses` (1/1)
- `buildings[].attributes.BuildingAddress` (1/1)
- `buildings[].attributes.LongName` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets` (1/1)
- `buildings[].quantity_sets` (1/1)
- `buildings[].storeys[].addresses` (1/1)
- `buildings[].storeys[].attributes.Elevation` (1/1)
- `buildings[].storeys[].attributes.LongName` (1/1)
- `buildings[].storeys[].attributes.Representation` (1/1)
- `buildings[].storeys[].property_sets` (1/1)
- `buildings[].storeys[].quantity_sets` (1/1)
- `classifications[].attributes.Description` (1/1)
- `classifications[].attributes.ReferenceTokens` (1/1)
- `classifications[].attributes.Specification` (1/1)
- `organisations[].attributes.Addresses` (2/2)
- `organisations[].attributes.Description` (1/2)
- `organisations[].attributes.Identification` (2/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.State` (1/1)
- `projected_crs[].attributes.MapProjection` (1/1)
- `projected_crs[].attributes.MapZone` (1/1)
- `projected_crs[].attributes.VerticalDatum` (1/1)
- `projects[].attributes.LongName` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `projects[].attributes.Phase` (1/1)
- `sites[].addresses` (2/2)
- `sites[].attributes.LandTitleNumber` (2/2)
- `sites[].attributes.LongName` (2/2)
- `sites[].attributes.ObjectType` (2/2)
- `sites[].attributes.RefLatitude` (2/2)
- `sites[].attributes.RefLongitude` (2/2)
- `sites[].attributes.Representation` (2/2)
- `sites[].attributes.SiteAddress` (2/2)
- `sites[].property_sets` (2/2)
- `sites[].quantity_sets` (2/2)
- `systems[].attributes.LongName` (1/1)
- `zones[].attributes.LongName` (1/1)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#35) | 1.0 | — | not declared |
| `height` (#35, m) | 3.4 | — | not declared |
| `footprint` (#35, m²) | 25.8 | — | not declared |
| `gross_area` (#35, m²) | 25.8 | — | not declared |
| `net_area` (#35, m²) | 24.6 | — | not declared |
| `volume` (#35, m³) | 86.9 | — | not declared |
| `storey_gross_area` (#45, m²) | 25.8 | — | not declared |
| `elevation` (#45, m) | 0.0 | — | not declared |
| `space_net_area` (#85, m²) | 18.5 | — | not declared |
| `space_net_area` (#135, m²) | 6.1 | — | not declared |

## `nbu-clinic/NBU_MedicalClinic_Arch.ifc`

Wall time 16.72 s. Peak RSS 465.8 MiB. IFC schema `IFC2X3`.

Empty top-level passport fields include `map_conversions`, `projected_crs`, `legacy_georeference`, `unassigned_storeys`, `documents`, `approvals`, `constraints`, `classifications`, `zones`, `systems`.

<details>
<summary>Empty nested passport fields</summary>

- `actors[].attributes.Addresses` (1/1)
- `actors[].attributes.FamilyName` (1/1)
- `actors[].attributes.Id` (1/1)
- `actors[].attributes.MiddleNames` (1/1)
- `actors[].attributes.PrefixTitles` (1/1)
- `actors[].attributes.Roles` (2/2)
- `actors[].attributes.SuffixTitles` (1/1)
- `actors[].roles` (2/2)
- `buildings[].addresses[].attributes.Country` (1/1)
- `buildings[].addresses[].attributes.Description` (1/1)
- `buildings[].addresses[].attributes.InternalLocation` (1/1)
- `buildings[].addresses[].attributes.PostalBox` (1/1)
- `buildings[].addresses[].attributes.PostalCode` (1/1)
- `buildings[].addresses[].attributes.Purpose` (1/1)
- `buildings[].addresses[].attributes.Region` (1/1)
- `buildings[].addresses[].attributes.UserDefinedPurpose` (1/1)
- `buildings[].attributes.Description` (1/1)
- `buildings[].attributes.ElevationOfRefHeight` (1/1)
- `buildings[].attributes.ElevationOfTerrain` (1/1)
- `buildings[].attributes.LongName` (1/1)
- `buildings[].attributes.Name` (1/1)
- `buildings[].attributes.ObjectType` (1/1)
- `buildings[].attributes.Representation` (1/1)
- `buildings[].property_sets[].attributes.Description` (1/1)
- `buildings[].property_sets[].members[].attributes.Description` (1/1)
- `buildings[].property_sets[].members[].attributes.Unit` (1/1)
- `buildings[].quantity_sets` (1/1)
- `buildings[].storeys[].addresses` (4/4)
- `buildings[].storeys[].attributes.Description` (4/4)
- `buildings[].storeys[].attributes.LongName` (4/4)
- `buildings[].storeys[].attributes.ObjectType` (4/4)
- `buildings[].storeys[].attributes.Representation` (4/4)
- `buildings[].storeys[].property_sets` (4/4)
- `buildings[].storeys[].quantity_sets` (4/4)
- `organisations[].attributes.Addresses` (2/2)
- `organisations[].attributes.Description` (2/2)
- `organisations[].attributes.Id` (2/2)
- `organisations[].attributes.Name` (1/2)
- `organisations[].attributes.Roles` (2/2)
- `organisations[].roles` (2/2)
- `owner_histories[].attributes.LastModifiedDate` (1/1)
- `owner_histories[].attributes.LastModifyingApplication` (1/1)
- `owner_histories[].attributes.LastModifyingUser` (1/1)
- `owner_histories[].attributes.State` (1/1)
- `projects[].attributes.Description` (1/1)
- `projects[].attributes.LongName` (1/1)
- `projects[].attributes.ObjectType` (1/1)
- `sites[].addresses` (1/1)
- `sites[].attributes.Description` (1/1)
- `sites[].attributes.LandTitleNumber` (1/1)
- `sites[].attributes.LongName` (1/1)
- `sites[].attributes.ObjectType` (1/1)
- `sites[].attributes.Representation` (1/1)
- `sites[].attributes.SiteAddress` (1/1)
- `sites[].property_sets` (1/1)
- `sites[].quantity_sets` (1/1)

</details>

| ТЭП key | Measured | Declared | Status |
| --- | ---: | ---: | --- |
| `storeys` (#36) | 3.0 | 4.0 | differ |
| `height` (#36, m) | 13.5 | — | not declared |
| `footprint` (#36, m²) | 2619.0 | — | not declared |
| `gross_area` (#36, m²) | 6645.8 | — | not declared |
| `net_area` (#36, m²) | 6645.8 | — | not declared |
| `volume` (#36, m³) | 19690.1 | — | not declared |
| `storey_gross_area` (#40, m²) | — | — | not measurable |
| `elevation` (#40, m) | — | -1.0 | not measurable |
| `storey_gross_area` (#43, m²) | 2451.4 | — | not declared |
| `elevation` (#43, m) | 2.1 | -0.0 | differ |
| `storey_gross_area` (#47, m²) | 2387.0 | — | not declared |
| `elevation` (#47, m) | — | 4.6 | not measurable |
| `storey_gross_area` (#51, m²) | 1807.4 | — | not declared |
| `elevation` (#51, m) | — | 9.3 | not measurable |
| `space_net_area` (#160, m²) | 136.8 | — | not declared |
| `space_net_area` (#872, m²) | 19.1 | — | not declared |
| `space_net_area` (#1035, m²) | 15.0 | — | not declared |
| `space_net_area` (#1217, m²) | 8.8 | — | not declared |
| `space_net_area` (#1373, m²) | 19.2 | — | not declared |
| `space_net_area` (#1573, m²) | 19.0 | — | not declared |
| `space_net_area` (#1694, m²) | 26.7 | — | not declared |
| `space_net_area` (#1856, m²) | 8.2 | — | not declared |
| `space_net_area` (#1961, m²) | 8.6 | — | not declared |
| `space_net_area` (#2059, m²) | 8.3 | — | not declared |
| `space_net_area` (#2172, m²) | 9.3 | — | not declared |
| `space_net_area` (#2287, m²) | 8.0 | — | not declared |
| `space_net_area` (#2413, m²) | 9.5 | — | not declared |
| `space_net_area` (#2513, m²) | 9.8 | — | not declared |
| `space_net_area` (#2643, m²) | 9.5 | — | not declared |
| `space_net_area` (#2775, m²) | 1.7 | — | not declared |
| `space_net_area` (#2866, m²) | 9.1 | — | not declared |
| `space_net_area` (#2986, m²) | 3.9 | — | not declared |
| `space_net_area` (#3092, m²) | 6.7 | — | not declared |
| `space_net_area` (#3177, m²) | 5.9 | — | not declared |
| `space_net_area` (#3370, m²) | 178.2 | — | not declared |
| `space_net_area` (#3997, m²) | 5.9 | — | not declared |
| `space_net_area` (#4148, m²) | 29.7 | — | not declared |
| `space_net_area` (#4425, m²) | 14.1 | — | not declared |
| `space_net_area` (#4632, m²) | 40.2 | — | not declared |
| `space_net_area` (#4929, m²) | 7.6 | — | not declared |
| `space_net_area` (#5065, m²) | 10.6 | — | not declared |
| `space_net_area` (#5284, m²) | 11.6 | — | not declared |
| `space_net_area` (#5402, m²) | 8.8 | — | not declared |
| `space_net_area` (#5521, m²) | 3.5 | — | not declared |
| `space_net_area` (#5612, m²) | 9.2 | — | not declared |
| `space_net_area` (#5725, m²) | 10.1 | — | not declared |
| `space_net_area` (#5837, m²) | 4.7 | — | not declared |
| `space_net_area` (#5941, m²) | 16.3 | — | not declared |
| `space_net_area` (#6102, m²) | 9.1 | — | not declared |
| `space_net_area` (#6225, m²) | 13.8 | — | not declared |
| `space_net_area` (#6367, m²) | 17.0 | — | not declared |
| `space_net_area` (#6494, m²) | 1.7 | — | not declared |
| `space_net_area` (#6606, m²) | 10.7 | — | not declared |
| `space_net_area` (#6717, m²) | 2.1 | — | not declared |
| `space_net_area` (#6794, m²) | 4.6 | — | not declared |
| `space_net_area` (#6885, m²) | 13.4 | — | not declared |
| `space_net_area` (#6997, m²) | 8.3 | — | not declared |
| `space_net_area` (#7111, m²) | 11.7 | — | not declared |
| `space_net_area` (#7230, m²) | 11.9 | — | not declared |
| `space_net_area` (#7321, m²) | 11.9 | — | not declared |
| `space_net_area` (#7418, m²) | 11.9 | — | not declared |
| `space_net_area` (#7526, m²) | 11.9 | — | not declared |
| `space_net_area` (#7659, m²) | 9.4 | — | not declared |
| `space_net_area` (#7771, m²) | 11.9 | — | not declared |
| `space_net_area` (#7875, m²) | 4.2 | — | not declared |
| `space_net_area` (#7977, m²) | 4.6 | — | not declared |
| `space_net_area` (#8104, m²) | 65.3 | — | not declared |
| `space_net_area` (#8314, m²) | 1.7 | — | not declared |
| `space_net_area` (#8414, m²) | 7.4 | — | not declared |
| `space_net_area` (#8549, m²) | 5.1 | — | not declared |
| `space_net_area` (#8661, m²) | 11.0 | — | not declared |
| `space_net_area` (#8775, m²) | 17.9 | — | not declared |
| `space_net_area` (#8906, m²) | 22.6 | — | not declared |
| `space_net_area` (#9062, m²) | 17.9 | — | not declared |
| `space_net_area` (#9181, m²) | 11.0 | — | not declared |
| `space_net_area` (#9290, m²) | 65.2 | — | not declared |
| `space_net_area` (#9471, m²) | 4.4 | — | not declared |
| `space_net_area` (#9571, m²) | 10.0 | — | not declared |
| `space_net_area` (#9683, m²) | 11.8 | — | not declared |
| `space_net_area` (#9774, m²) | 8.5 | — | not declared |
| `space_net_area` (#9887, m²) | 10.2 | — | not declared |
| `space_net_area` (#10008, m²) | 11.9 | — | not declared |
| `space_net_area` (#10134, m²) | 11.9 | — | not declared |
| `space_net_area` (#10246, m²) | 11.9 | — | not declared |
| `space_net_area` (#10337, m²) | 11.9 | — | not declared |
| `space_net_area` (#10435, m²) | 11.9 | — | not declared |
| `space_net_area` (#10539, m²) | 2.1 | — | not declared |
| `space_net_area` (#10617, m²) | 22.2 | — | not declared |
| `space_net_area` (#10737, m²) | 1.7 | — | not declared |
| `space_net_area` (#10859, m²) | 15.4 | — | not declared |
| `space_net_area` (#10992, m²) | 6.1 | — | not declared |
| `space_net_area` (#11091, m²) | 13.9 | — | not declared |
| `space_net_area` (#11292, m²) | 29.8 | — | not declared |
| `space_net_area` (#11512, m²) | 5.9 | — | not declared |
| `space_net_area` (#11641, m²) | 5.5 | — | not declared |
| `space_net_area` (#11762, m²) | 11.1 | — | not declared |
| `space_net_area` (#11867, m²) | 7.3 | — | not declared |
| `space_net_area` (#11957, m²) | 14.6 | — | not declared |
| `space_net_area` (#12049, m²) | 9.0 | — | not declared |
| `space_net_area` (#12167, m²) | 9.0 | — | not declared |
| `space_net_area` (#12290, m²) | 55.4 | — | not declared |
| `space_net_area` (#12555, m²) | 10.4 | — | not declared |
| `space_net_area` (#12652, m²) | 0.5 | — | not declared |
| `space_net_area` (#12766, m²) | 12.8 | — | not declared |
| `space_net_area` (#12913, m²) | 9.0 | — | not declared |
| `space_net_area` (#13010, m²) | 5.1 | — | not declared |
| `space_net_area` (#13100, m²) | 3.5 | — | not declared |
| `space_net_area` (#13197, m²) | 9.0 | — | not declared |
| `space_net_area` (#13281, m²) | 9.2 | — | not declared |
| `space_net_area` (#13392, m²) | 35.9 | — | not declared |
| `space_net_area` (#13554, m²) | 10.8 | — | not declared |
| `space_net_area` (#13661, m²) | 9.1 | — | not declared |
| `space_net_area` (#13779, m²) | 4.4 | — | not declared |
| `space_net_area` (#13871, m²) | 4.4 | — | not declared |
| `space_net_area` (#13970, m²) | 13.7 | — | not declared |
| `space_net_area` (#14089, m²) | 4.7 | — | not declared |
| `space_net_area` (#14188, m²) | 21.1 | — | not declared |
| `space_net_area` (#14296, m²) | 27.2 | — | not declared |
| `space_net_area` (#14449, m²) | 46.7 | — | not declared |
| `space_net_area` (#14658, m²) | 8.7 | — | not declared |
| `space_net_area` (#14765, m²) | 14.4 | — | not declared |
| `space_net_area` (#14895, m²) | 8.9 | — | not declared |
| `space_net_area` (#15037, m²) | 7.9 | — | not declared |
| `space_net_area` (#15148, m²) | 4.8 | — | not declared |
| `space_net_area` (#15231, m²) | 5.6 | — | not declared |
| `space_net_area` (#15326, m²) | 8.1 | — | not declared |
| `space_net_area` (#15483, m²) | 115.1 | — | not declared |
| `space_net_area` (#15708, m²) | 10.6 | — | not declared |
| `space_net_area` (#15820, m²) | 18.3 | — | not declared |
| `space_net_area` (#15939, m²) | 8.6 | — | not declared |
| `space_net_area` (#16036, m²) | 8.6 | — | not declared |
| `space_net_area` (#16142, m²) | 9.9 | — | not declared |
| `space_net_area` (#16254, m²) | 6.2 | — | not declared |
| `space_net_area` (#16360, m²) | 12.5 | — | not declared |
| `space_net_area` (#16487, m²) | 51.0 | — | not declared |
| `space_net_area` (#16880, m²) | 7.3 | — | not declared |
| `space_net_area` (#16972, m²) | 8.1 | — | not declared |
| `space_net_area` (#17088, m²) | 8.5 | — | not declared |
| `space_net_area` (#17222, m²) | 5.1 | — | not declared |
| `space_net_area` (#17372, m²) | 27.3 | — | not declared |
| `space_net_area` (#17676, m²) | 12.4 | — | not declared |
| `space_net_area` (#17817, m²) | 41.7 | — | not declared |
| `space_net_area` (#18085, m²) | 8.8 | — | not declared |
| `space_net_area` (#18251, m²) | 4.9 | — | not declared |
| `space_net_area` (#18387, m²) | 8.9 | — | not declared |
| `space_net_area` (#18529, m²) | 51.2 | — | not declared |
| `space_net_area` (#18788, m²) | 4.2 | — | not declared |
| `space_net_area` (#18879, m²) | 9.4 | — | not declared |
| `space_net_area` (#18963, m²) | 3.9 | — | not declared |
| `space_net_area` (#19068, m²) | 8.9 | — | not declared |
| `space_net_area` (#19152, m²) | 4.1 | — | not declared |
| `space_net_area` (#19267, m²) | 9.4 | — | not declared |
| `space_net_area` (#19393, m²) | 4.4 | — | not declared |
| `space_net_area` (#19507, m²) | 3.3 | — | not declared |
| `space_net_area` (#19612, m²) | 21.5 | — | not declared |
| `space_net_area` (#19768, m²) | 3.4 | — | not declared |
| `space_net_area` (#19866, m²) | 5.3 | — | not declared |
| `space_net_area` (#19957, m²) | 3.4 | — | not declared |
| `space_net_area` (#20048, m²) | 23.0 | — | not declared |
| `space_net_area` (#20179, m²) | 28.2 | — | not declared |
| `space_net_area` (#20305, m²) | 9.0 | — | not declared |
| `space_net_area` (#20403, m²) | 9.1 | — | not declared |
| `space_net_area` (#20508, m²) | 14.8 | — | not declared |
| `space_net_area` (#20642, m²) | 65.2 | — | not declared |
| `space_net_area` (#20927, m²) | 13.6 | — | not declared |
| `space_net_area` (#21026, m²) | 1.7 | — | not declared |
| `space_net_area` (#21118, m²) | 3.9 | — | not declared |
| `space_net_area` (#21310, m²) | 38.9 | — | not declared |
| `space_net_area` (#21554, m²) | 13.9 | — | not declared |
| `space_net_area` (#21748, m²) | 25.7 | — | not declared |
| `space_net_area` (#22115, m²) | 13.4 | — | not declared |
| `space_net_area` (#22296, m²) | 8.4 | — | not declared |
| `space_net_area` (#22387, m²) | 13.6 | — | not declared |
| `space_net_area` (#22479, m²) | 24.9 | — | not declared |
| `space_net_area` (#22634, m²) | 10.0 | — | not declared |
| `space_net_area` (#22746, m²) | 14.8 | — | not declared |
| `space_net_area` (#22851, m²) | 14.9 | — | not declared |
| `space_net_area` (#22955, m²) | 10.5 | — | not declared |
| `space_net_area` (#23092, m²) | 11.1 | — | not declared |
| `space_net_area` (#23206, m²) | 11.0 | — | not declared |
| `space_net_area` (#23314, m²) | 10.8 | — | not declared |
| `space_net_area` (#23429, m²) | 10.5 | — | not declared |
| `space_net_area` (#23544, m²) | 7.3 | — | not declared |
| `space_net_area` (#23662, m²) | 31.8 | — | not declared |
| `space_net_area` (#23874, m²) | 10.3 | — | not declared |
| `space_net_area` (#24011, m²) | 6.9 | — | not declared |
| `space_net_area` (#24144, m²) | 2.0 | — | not declared |
| `space_net_area` (#24255, m²) | 31.5 | — | not declared |
| `space_net_area` (#24394, m²) | 8.1 | — | not declared |
| `space_net_area` (#24488, m²) | 11.0 | — | not declared |
| `space_net_area` (#24608, m²) | 31.9 | — | not declared |
| `space_net_area` (#24777, m²) | 10.3 | — | not declared |
| `space_net_area` (#24889, m²) | 3.2 | — | not declared |
| `space_net_area` (#24993, m²) | 10.9 | — | not declared |
| `space_net_area` (#25103, m²) | 16.5 | — | not declared |
| `space_net_area` (#25298, m²) | 14.3 | — | not declared |
| `space_net_area` (#25466, m²) | 10.5 | — | not declared |
| `space_net_area` (#25570, m²) | 10.2 | — | not declared |
| `space_net_area` (#25668, m²) | 4.6 | — | not declared |
| `space_net_area` (#25780, m²) | 13.3 | — | not declared |
| `space_net_area` (#25920, m²) | 5.0 | — | not declared |
| `space_net_area` (#26036, m²) | 11.0 | — | not declared |
| `space_net_area` (#26159, m²) | 8.8 | — | not declared |
| `space_net_area` (#26286, m²) | 10.1 | — | not declared |
| `space_net_area` (#26414, m²) | 28.6 | — | not declared |
| `space_net_area` (#26589, m²) | 9.1 | — | not declared |
| `space_net_area` (#26680, m²) | 19.8 | — | not declared |
| `space_net_area` (#26781, m²) | 10.3 | — | not declared |
| `space_net_area` (#26914, m²) | 7.7 | — | not declared |
| `space_net_area` (#27027, m²) | 8.5 | — | not declared |
| `space_net_area` (#27133, m²) | 17.4 | — | not declared |
| `space_net_area` (#27310, m²) | 16.1 | — | not declared |
| `space_net_area` (#27521, m²) | 10.0 | — | not declared |
| `space_net_area` (#27699, m²) | 12.4 | — | not declared |
| `space_net_area` (#27882, m²) | 8.3 | — | not declared |
| `space_net_area` (#27965, m²) | 9.2 | — | not declared |
| `space_net_area` (#28057, m²) | 8.7 | — | not declared |
| `space_net_area` (#28179, m²) | 19.4 | — | not declared |
| `space_net_area` (#28375, m²) | 226.0 | — | not declared |
| `space_net_area` (#28745, m²) | 11.2 | — | not declared |
| `space_net_area` (#28850, m²) | 8.5 | — | not declared |
| `space_net_area` (#28947, m²) | 8.3 | — | not declared |
| `space_net_area` (#29052, m²) | 13.3 | — | not declared |
| `space_net_area` (#29165, m²) | 15.7 | — | not declared |
| `space_net_area` (#29303, m²) | 14.5 | — | not declared |
| `space_net_area` (#29453, m²) | 2.3 | — | not declared |
| `space_net_area` (#29559, m²) | 4.2 | — | not declared |
| `space_net_area` (#29686, m²) | 12.7 | — | not declared |
| `space_net_area` (#29798, m²) | 9.9 | — | not declared |
| `space_net_area` (#29913, m²) | 9.0 | — | not declared |
| `space_net_area` (#30045, m²) | 8.7 | — | not declared |
| `space_net_area` (#30167, m²) | 82.1 | — | not declared |
| `space_net_area` (#30467, m²) | 10.0 | — | not declared |
| `space_net_area` (#30573, m²) | 29.4 | — | not declared |
| `space_net_area` (#30701, m²) | 32.1 | — | not declared |
| `space_net_area` (#30813, m²) | 20.1 | — | not declared |
| `space_net_area` (#30975, m²) | 28.4 | — | not declared |
| `space_net_area` (#31173, m²) | 12.2 | — | not declared |
| `space_net_area` (#31303, m²) | 27.6 | — | not declared |
| `space_net_area` (#31535, m²) | 24.9 | — | not declared |
| `space_net_area` (#31783, m²) | 11.5 | — | not declared |
| `space_net_area` (#31955, m²) | 20.9 | — | not declared |
| `space_net_area` (#32207, m²) | 8.0 | — | not declared |
| `space_net_area` (#32331, m²) | 8.6 | — | not declared |
| `space_net_area` (#32456, m²) | 1.9 | — | not declared |
| `space_net_area` (#32558, m²) | 22.6 | — | not declared |
| `space_net_area` (#32732, m²) | 9.2 | — | not declared |
| `space_net_area` (#32816, m²) | 4.1 | — | not declared |
| `space_net_area` (#32914, m²) | 5.0 | — | not declared |
| `space_net_area` (#33006, m²) | 9.2 | — | not declared |
| `space_net_area` (#33097, m²) | 11.7 | — | not declared |
| `space_net_area` (#33194, m²) | 9.2 | — | not declared |
| `space_net_area` (#33286, m²) | 14.2 | — | not declared |
| `space_net_area` (#33409, m²) | 9.5 | — | not declared |
| `space_net_area` (#33539, m²) | 9.1 | — | not declared |
| `space_net_area` (#33645, m²) | 8.9 | — | not declared |
| `space_net_area` (#33765, m²) | 9.8 | — | not declared |
| `space_net_area` (#33877, m²) | 8.4 | — | not declared |
| `space_net_area` (#33968, m²) | 8.5 | — | not declared |
| `space_net_area` (#34059, m²) | 8.3 | — | not declared |
| `space_net_area` (#34160, m²) | 8.7 | — | not declared |
| `space_net_area` (#34286, m²) | 8.1 | — | not declared |
| `space_net_area` (#34390, m²) | 2.8 | — | not declared |
| `space_net_area` (#34481, m²) | 8.4 | — | not declared |
| `space_net_area` (#34586, m²) | 4.4 | — | not declared |
| `space_net_area` (#34692, m²) | 9.9 | — | not declared |
| `space_net_area` (#34783, m²) | 8.8 | — | not declared |
| `space_net_area` (#34885, m²) | 6.7 | — | not declared |
| `space_net_area` (#35018, m²) | 14.4 | — | not declared |
| `space_net_area` (#35116, m²) | 14.2 | — | not declared |
| `space_net_area` (#35290, m²) | 65.5 | — | not declared |
| `space_net_area` (#35530, m²) | 74.4 | — | not declared |
| `space_net_area` (#35711, m²) | 59.9 | — | not declared |
| `space_net_area` (#35858, m²) | 95.5 | — | not declared |
| `space_net_area` (#36017, m²) | 7.4 | — | not declared |
| `space_net_area` (#36173, m²) | 26.4 | — | not declared |
| `space_net_area` (#36293, m²) | 78.9 | — | not declared |
| `space_net_area` (#36435, m²) | 578.7 | — | not declared |
| `space_net_area` (#36909, m²) | 50.9 | — | not declared |
| `space_net_area` (#37104, m²) | 1564.3 | — | not declared |
| `space_net_area` (#37514, m²) | 14.8 | — | not declared |
| `space_net_area` (#37643, m²) | 14.8 | — | not declared |
| `space_net_area` (#37762, m²) | 58.0 | — | not declared |

## Skipped over 60 MB

- `210king/Autodesk-Research_210-King.ifc` (155,148,490 bytes)
- `ISSUE_098_R8_F1_MAB_AR_M3_XX_XXX_MO_7000.ifc` (72,882,778 bytes)
- `riverside/arc_ifc4.ifc` (80,937,122 bytes)
- `sixty5/arc.ifc` (342,657,851 bytes)

`Autodesk-Research_210-King.ifc` matches `ar` in `Research`. Its discipline
was left unconfirmed because it exceeds the cutoff.

## Looks wrong

The checks use unrounded values and compare metrics for the same IFC building.
Axiom's total volume can include below-ground bands. The reported footprint
and height describe the above-ground envelope. A threshold breach needs that scope checked against the model.

- **`ISSUE_068_ARK_NUS_skolebygg.ifc`, building #118.** The height of 144.3 m
  and volume of 250,096.3 m³ look high for four measured above-ground storeys.
  Measured storey elevations range from 126.1 to 143.4 m, while their declared
  elevations range from −4.0 to 12.0 m. The roughly 130 m offset suggests that
  the geometry and declared levels use different vertical datums. The volume
  screen misses this case because it uses the suspect height.
- **`bimcollab/01_BIMcollab_Example_ARC.ifc`, building #89787.** Measured net
  area is 1,456.9 m² against 1,258.5 m² measured gross area, a 198.4 m² excess.
  The IFC declares 1,603.9 m² gross. The measured gross area comes from storey
  geometry, and the net area sums individual space areas. The coverage of those
  two calculations needs confirmation.
- **`nbu-clinic/NBU_MedicalClinic_Arch.ifc`, building #36.** Net area is about
  0.0022 m² above gross in the raw output. Both round to 6,645.8 m². This is a
  negligible difference at the displayed precision.

Across the eight runs, no measured building had zero storeys, and no total
volume exceeded 1.2 × footprint × height.
