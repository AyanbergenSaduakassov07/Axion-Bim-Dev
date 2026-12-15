# W52 corpus ingest sweep (2026-12-15)

Probe per file: `ifcopenshell.open`, `axiom.extract.extract`, `read_passport`, `run_norms(model, 1)` (no building use given, so norm verdicts are `insufficient_data` by design).

Result: 63 corpus files (building, MEP, structure, rail, road, bridge; IFC2X3, IFC4, IFC4X3_ADD2; Revit exports). 62 read end to end. 1 unreadable: `Clinic_MEP.ifc` is corrupt (NUL bytes inside entity #73829, so STEP parsing fails); the CLI now reports it as `error: ... is not a readable IFC file` with exit 2 instead of a traceback.

After the IFC2X3 fix the norm step was re-run only on `sixty5/arc.ifc` and `NBU_MedicalClinic_Arch.ifc`; the other 10 large files were not re-run.

Found by the sweep and fixed:
- Norm runner crashed on IFC2X3 models once wave 3 added a rule on `IfcPipeSegment` (class absent in IFC2X3). `run_norms` now skips classes the schema lacks (941b8b9, regression test in `tests/test_kz_norms_wave3.py`).
- Corrupt IFC gave a raw traceback in `axiom inspect` (b2801c3).

Known cost, not fixed: `sixty5/arc.ifc` (16.8k products) took 38 s and 4.6 GB peak RSS in the norm step. `NBU_MedicalClinic_Eng-MEP.ifc` (198 MB) peaks at 2.6 GB. Files under 60 MB peak under 810 MB.

Not covered: norm verdicts with a real building use, geometry rules on the large models, Archicad-native exports (none in the corpus).
