"""The committed Revit user-defined pset files match what the IDS packs generate."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("export_revit_psets", ROOT / "scripts/export_revit_psets.py")
assert _spec and _spec.loader
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def test_committed_files_match_ids() -> None:
    files = gen.build()
    assert files, "no pack produced a Revit pset file"
    for path, text in files.items():
        assert path.read_text(encoding="utf-8") == text, (
            f"{path.name} is stale; run scripts/export_revit_psets.py"
        )


def test_type_psets_target_type_classes() -> None:
    text = (ROOT / "standards/kz-mep" / gen.OUT_NAME).read_text(encoding="utf-8")
    assert "PropertySet:\tPset_PipeSegmentTypeCommon\tT\tIFCPIPESEGMENTTYPE" in text
    assert "\tNominalDiameter\tPositiveLength" in text
    assert (
        "PropertySet:\tPset_ElectricalDeviceCommon\tI\tIFCELECTRICDISTRIBUTIONBOARD,IFCLIGHTFIXTURE" in text
    )
