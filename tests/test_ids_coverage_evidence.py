"""Retained IDS skips keep distinct identities and the elements that were not checked."""

from collections.abc import Callable
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid

from axiom.ids import run_ids
from tests.test_ids import STRUCTURAL


def test_each_skipped_subtype_retains_unique_element_evidence(
    tmp_path: Path,
    ifc_path: Callable[[str], Path],
) -> None:
    model = ifcopenshell.open(str(ifc_path("clean")))
    gids = {ifcopenshell.guid.new(), ifcopenshell.guid.new()}
    for gid in gids:
        model.createIfcWallStandardCase(gid, None, "Skipped subtype", None, None, None, None, None, None)
    source = tmp_path / "subtypes.ifc"
    model.write(str(source))
    output = run_ids(source, STRUCTURAL, 1)
    assert len({f.identity_key for f in output.findings}) == len(output.findings)
    skipped = [f for f in output.findings if f.status == "not_evaluated"]
    assert {f.global_id for f in skipped} == gids
    assert all(f.actual and f.evidence["reason"] == "subtype_not_checked" for f in skipped)
    assert output.counts["IDS:STR-WALL"] == {"pass": 6, "warning": 1, "not_evaluated": 2}
