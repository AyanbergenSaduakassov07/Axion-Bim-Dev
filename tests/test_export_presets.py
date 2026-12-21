import json
from pathlib import Path


def test_revit_ifc_export_preset_has_required_settings() -> None:
    path = Path(__file__).resolve().parents[1] / "standards/kz/revit-ifc-export.reference.json"
    preset = json.loads(path.read_text(encoding="utf-8"))

    assert {
        "IFCVersion": "IFC4RV",
        "StoreIFCGUID": True,
        "ExportBaseQuantities": True,
        "SpaceBoundaries": 0,
        "ExportUserDefinedPsets": False,
        "ExportUserDefinedPsetsFileName": None,
    }.items() <= preset["settings"].items()
    assert preset["settings"].keys() <= preset["notes"].keys()
    assert preset["importable"] is False
    assert "TODO" in preset["notes"]["ExportUserDefinedPsets"]
