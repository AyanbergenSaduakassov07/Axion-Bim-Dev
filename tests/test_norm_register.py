from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CHECKABLE = {"ifc_geometry", "ifc_property", "needs_input", "not_model"}
MODEL_CHECKS = {"ifc_geometry", "ifc_property"}
REGISTER = ROOT / "standards/kz/norm-register.yaml"
DOCUMENTS = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))["documents"]


def normalize(text: str) -> str:
    return " ".join(text.replace("\u00ad", "").replace("\ufffe", "").split())


def test_norm_register_schema() -> None:
    assert DOCUMENTS
    designations = [document["designation"] for document in DOCUMENTS]
    assert len(designations) == len(set(designations))
    ids = []
    for document in DOCUMENTS:
        assert document["designation"] and document["title"] and document["edition"]
        if document["clauses"]:
            assert document["file_stem"]
        for clause in document["clauses"]:
            assert clause["id"].startswith(document["designation"] + " ")
            ids.append(clause["id"])
            for fragment in (clause, *clause.get("additional_quotes", [])):
                assert 0 < len(fragment["quote"]) <= 600 and normalize(fragment["quote"])
                assert type(fragment["txt_line"]) is int and fragment["txt_line"] > 0
            assert clause["checkable"] in CHECKABLE
            assert set(clause["object_types"]) <= set(document["applies_to"])
            if clause["checkable"] in MODEL_CHECKS:
                assert clause["ifc_mapping"] and clause["threshold"]
            if clause["checkable"] == "needs_input":
                assert clause["input"]
    assert ids and len(ids) == len(set(ids))


def test_tep_annexes_have_all_clauses() -> None:
    for designation, annex, count in (("СП РК 3.02-101-2012", "А", 8), ("СП РК 3.02-107-2014", "Б", 10)):
        document = next(document for document in DOCUMENTS if document["designation"] == designation)
        prefix = f"{designation} Прил. {annex} {annex}."
        clauses = {row["id"] for row in document["clauses"] if row["checkable"] == "ifc_geometry"}
        assert {f"{prefix}{index}" for index in range(1, count + 1)} <= clauses


@pytest.mark.parametrize(
    "document",
    [document for document in DOCUMENTS if document["clauses"]],
    ids=lambda doc: doc["designation"],
)
def test_norm_register_quotes(document: dict) -> None:
    source_dirs = (ROOT / "data/sprk", ROOT.with_name("axiom-bim-dev") / "data/sprk")
    filename = document["file_stem"] + ".txt"
    source = next(
        (directory / filename for directory in source_dirs if (directory / filename).is_file()), None
    )
    if source is None:
        pytest.skip(f"Local ЕГФНТД text extract unavailable: {filename}")
    lines = source.read_text(encoding="utf-8").split("\n")
    for clause in document["clauses"]:
        for fragment in (clause, *clause.get("additional_quotes", [])):
            index = fragment["txt_line"] - 1
            window = normalize(" ".join(lines[max(0, index - 40) : index + 41]))
            prefix = normalize(fragment["quote"])[:60]
            assert prefix in window, f"{clause['id']} ({filename}:{index + 1})"


def test_every_implemented_clause_has_basis() -> None:
    implemented = [c for d in DOCUMENTS for c in d["clauses"] if c.get("implemented")]
    assert implemented
    assert [c["id"] for c in implemented if c.get("basis") not in {"derived", "declared"}] == []
    clauses = [c for d in DOCUMENTS for c in d["clauses"]]
    assert not [c["id"] for c in clauses if c.get("basis") and not c.get("implemented")]
