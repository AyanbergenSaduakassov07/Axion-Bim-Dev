# Working with Archicad

Axiom does not write into `.pln` files. As with [Revit](revit.md), the hand-off is IFC in and BCF out: Archicad
exports IFC, Axiom checks it, Axiom exports the issues as BCF, and Archicad's Issue Organizer opens them on
the right element. The designer fixes the model, exports IFC again, and Axiom checks the new revision.

> **Status (P25 W46):** the steps below follow Archicad's documented IFC and BCF workflow. They have **not yet
> been run end to end in a licensed Archicad** against Axiom. Owner action 4 in [P25 plan](p25/plan.md) records
> that check. Until it is done, treat menu names as approximate for your Archicad version.

## The loop

1. **Archicad → IFC.** *File › Save As…*, type *IFC*, and choose a translator. Use the IFC4 Reference View
   translator if your version has one, otherwise Coordination View 2.0 (IFC2x3). In the translator settings
   (*File › Interoperability › IFC › IFC Translators…*):
   - export **zones as IfcSpace** (room checks, areas and the room programme need them);
   - keep **IFC Global IDs** of elements (Archicad keeps them stable between exports by default; do not
     reset them, or Axiom will show the elements as removed and added);
   - include **base quantities**;
   - export the **storey structure** as IfcBuildingStorey with the real storey names (ЭТ-1, ЭТ-2…).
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
