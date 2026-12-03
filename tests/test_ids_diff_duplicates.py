import pytest
from ifctester import ids

from axiom.ids.diff import diff_ids


def _document(*specifications: ids.Specification) -> ids.Ids:
    document = ids.Ids()
    document.specifications.extend(specifications)
    return document


@pytest.mark.parametrize("identifier", ["SPEC-1", None])
def test_ids_diff_reports_change_in_first_occurrence(identifier: str | None) -> None:
    first = ids.Specification(name="Walls", identifier=identifier)
    second = ids.Specification(name="Walls", identifier=identifier, description="Second")
    revised = ids.Specification(name="Walls", identifier=identifier, description="First revised")

    assert diff_ids(_document(first, second), _document(revised, second)) == {
        "added": [],
        "removed": [],
        "changed": [{"key": identifier or "Walls", "name": "Walls", "parts": ["description"]}],
        "unchanged": 1,
    }


def test_ids_diff_reports_removal_of_second_occurrence() -> None:
    first = ids.Specification(name="Walls", identifier="SPEC-1")
    second = ids.Specification(name="Slabs", identifier="SPEC-1")

    assert diff_ids(_document(first, second), _document(first)) == {
        "added": [],
        "removed": [{"key": "SPEC-1#2", "name": "Slabs"}],
        "changed": [],
        "unchanged": 1,
    }


def test_ids_diff_keeps_literal_keys_that_look_like_occurrence_keys() -> None:
    first = ids.Specification(name="Walls", identifier="SPEC-1")
    second = ids.Specification(name="Slabs", identifier="SPEC-1")
    literal = ids.Specification(name="Beams", identifier="SPEC-1#2")

    assert diff_ids(_document(first, literal, second), _document(first)) == {
        "added": [],
        "removed": [{"key": "SPEC-1#2", "name": "Beams"}, {"key": "SPEC-1#2#", "name": "Slabs"}],
        "changed": [],
        "unchanged": 1,
    }


def test_ids_diff_preserves_output_for_unique_keys() -> None:
    wall = ids.Specification(name="Walls", identifier="SPEC-1")
    slab = ids.Specification(name="Slabs")
    revised = ids.Specification(name="Walls revised", identifier="SPEC-1")
    beam = ids.Specification(name="Beams")

    assert diff_ids(_document(wall, slab), _document(revised, beam)) == {
        "added": [{"key": "Beams", "name": "Beams"}],
        "removed": [{"key": "Slabs", "name": "Slabs"}],
        "changed": [{"key": "SPEC-1", "name": "Walls revised", "parts": ["name"]}],
        "unchanged": 0,
    }
