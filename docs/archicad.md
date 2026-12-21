# Working with Archicad

Axiom does not write into `.pln` files. As with [Revit](revit.md), the hand-off is IFC in and BCF out: Archicad
exports IFC, Axiom checks it, Axiom exports the issues as BCF, and Archicad's Issue Organizer opens them on
the right element. The designer fixes the model, exports IFC again, and Axiom checks the new revision.

> **Status (P25 W46):** the steps below follow Archicad's documented IFC and BCF workflow. They have **not yet
> been run end to end in a licensed Archicad** against Axiom. Owner action 4 in [P25 plan](p25/plan.md) records
> that check. Until it is done, treat menu names as approximate for your Archicad version.

## The loop

1. **Archicad → IFC.** *File › Save As…*, type *IFC*, and choose a translator using the
   [settings below](#ifc-translator-settings).
2. **Axiom.** Upload the IFC as the next revision of the model. It runs the audit and the comparison.
3. **Axiom → BCF.** *Export report* › **BCF 2.1** (the safest choice for Archicad), or from the CLI:
   ```bash
   uv run axiom report <audit-id> --format bcf21 --out issues.bcf
   ```
4. **BCF → Archicad.** Open the Issue Organizer and import `issues.bcf`. Each issue lists its element by IFC
   GlobalId; selecting it in the organizer highlights the element and opens its viewpoint.
5. **Fix and repeat.** Fix the element, export IFC again (step 1) and upload it. Topic GUIDs are stable
   across revisions, so a new BCF export updates the same issues instead of adding duplicates.
6. **Archicad → Axiom (optional).** Export the issues back from the Issue Organizer as BCF and use **Import BCF**
   on the model's issues page. Exported topics update their issues; comments go to the issue history.

## IFC translator settings

Open *File › Interoperability › IFC › IFC Translators…* and select a translator for export.

| Setting | Value for Axiom exports |
| --- | --- |
| IFC schema and Model View Definition | Use **IFC4 Reference View** if available, otherwise **IFC2x3 Coordination View 2.0**. Space boundaries are outside RV 1.2: when space-boundary checks matter, use IFC2x3 CV2.0 (or IFC4 DTV); with RV, Axiom MVD-002 warns on `IfcRelSpaceBoundary`. |
| Zones | Include zones in the export scope and check that they appear as `IfcSpace` for room and area checks. |
| Storeys | Check that the IFC contains the model's storeys as `IfcBuildingStorey` with their actual names (ЭТ-1, ЭТ-2…). |
| IFC Global IDs | Retain IFC GlobalIds for revision matching and BCF. The option name varies by Archicad version; check the translator's ID settings. |
| Data Conversion › IFC Base Quantities | Enable to include the IFC quantity takeoffs. |
| Data Conversion › IFC Space Boundaries | Enable only with IFC2x3 CV2.0 or IFC4 DTV. Leave off for IFC4 Reference View (outside RV 1.2; Axiom MVD-002 warns). |
| Property Mapping for Export | TODO: no `Axiom_KzNorm` mapping ships yet. Once authored, map project values to the applicable `Axiom_KzNorm` properties on the documented IFC entities. Preserve property names, types and units, and include the mapped properties in **Export IFC Properties**. |

Graphisoft documents [Data Conversion](https://help.graphisoft.com/AC/30/INT/Topics/121_IFC/121_IFC-42.html)
and [custom property mapping](https://help.graphisoft.com/AC/30/INT/Topics/121_IFC/121_IFC-15.html).
Use the [KZ norm register](standards/norm-register.md) and [declaration conventions](p25/w59-declared-skipped.md)
for the project inputs.

## What changes compared with Revit

| | Revit | Archicad |
|---|---|---|
| Element id in the BCF viewpoint | `IfcGuid` + `AuthoringToolId` (Revit ElementId from `IfcElement.Tag`) | `IfcGuid` only; the Issue Organizer finds elements by IFC GlobalId |
| GlobalId stability | needs *Store the IFC GUID* turned on | kept by default |
| Rooms | Revit Rooms → IfcSpace when *Export rooms* is on | Zones → IfcSpace in the translator |
| BCF tool | a BCF add-in or ACC Issues | built-in Issue Organizer |

## Typical findings from a default Archicad export

These come from export settings, not design errors. Axiom groups them under **Fix in the export settings**:

- spaces missing: zones were not exported, or the zone category has no IFC mapping;
- missing base quantities: *base quantities* was off in the translator;
- elements without a storey: the element sits on a storey that is not exported, or on a hidden layer
  combination.

## Checked

- **Not checked yet:** an Archicad export with the settings above passing with zero exporter-settings blocking
  findings, and a BCF round trip in the Issue Organizer. Both are on the P25 exit gate (item 7).
