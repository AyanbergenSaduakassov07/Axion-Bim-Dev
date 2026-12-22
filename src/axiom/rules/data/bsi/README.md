# buildingSMART definitions used by the bSI rules

The CSVs are verbatim copies from buildingSMART/ifc-gherkin-rules at
`981a20665ea362847b6e8c68d38038a32daef5ae`. The upstream paths are
`features/resources/{IFC2X3,IFC4,IFC4X3}/pset_definitions.csv` and
`features/resources/{IFC4,IFC4X3}/qto_definitions.csv`, and (GEM004, GEM052)
`features/resources/{IFC2X3,IFC4,IFC4X3}/valid_ShapeRepresentationType.csv`,
`valid_TopologyRepresentationType.csv` and `{IFC4,IFC4X3}/valid_ShapeRepresentationIdentifier.csv`.
`csmap_datum_keys.csv` is `features/resources/csmap_datum_keys.csv` (GRF004, GRF007; CS-MAP datum keys, BSD, Autodesk).

**Local deviation (2026-12-01).** Two upstream rows in `IFC2X3/pset_definitions.csv` are not valid
Python literals and made PSE001 report every `Pset_ElementShading` / `Pset_SpaceThermalPHistory` as
not evaluated (6,868 errors on one Revit hospital model, so the gate could never decide). Fixed quoting only:
`Pset_ElementShading` Azimuth/Inclination `'instance': IfcPositivePlaneAngleMeasure'` → `'instance': 'IfcPositivePlaneAngleMeasure'`;
`Pset_SpaceThermalPHistory` `[IfcPositiveRatioMeasure]` → `['IfcPositiveRatioMeasure']`.
`tests/test_rules_bsi_psets.py::test_every_pinned_definition_parses` guards it.

MIT License

Copyright (c) buildingSMART International Ltd

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
