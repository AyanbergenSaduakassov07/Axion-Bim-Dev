"""Regression tests for the 2026-12-22 AI norm audit fixes (advisory, not the G-10 sign-off)."""

import ifcopenshell.guid
import pytest

from axiom.rules.kz_norms import run_norms
from tests.test_kz_mgn import _pset
from tests.test_kz_norms import _fixture, _part, _quantity

INPUTS = "Axiom_KzNorm"
DOCS = {
    "evac": "2.02-01-2023",
    "home": "3.02-101-2012",
    "public": "3.02-107-2014",
    "admin": "3.02-108-2013",
    "pre": "3.02-110-2012",
    "health": "3.02-113-2014",
    "access": "3.06-101-2012",
    "lift": "3.02-109-2012",
}


def counts(model: object, doc: str, clause: str) -> dict[str, int]:
    return run_norms(model, 42).counts[f"KZ-NORM-{DOCS[doc]}-{clause}"]


def declare(element: object, **values: object) -> None:
    model = element.file
    _pset(
        element,
        INPUTS,
        **{k: model.createIfcLengthMeasure(v * 1000) if isinstance(v, float) else v for k, v in values.items()},
    )


def test_egress_landing_applies_to_every_use() -> None:
    for use in ("public", "school", "healthcare", "multifunctional"):
        model, building = _fixture(use)
        stair = _part(building, "IfcStair")
        landing = _part(stair, "IfcSlab")
        landing.PredefinedType = "LANDING"
        flight = _part(stair, "IfcStairFlight")
        model.createIfcRelConnectsElements(ifcopenshell.guid.new(), None, None, None, None, landing, flight)
        for obj, width in ((flight, 1200), (landing, 1000)):
            _pset(obj, f"Pset_{obj.is_a()[3:]}Common", ClearWidth=model.createIfcLengthMeasure(width))
        declare(landing, OnEgressRoute=True, AdjoiningFlightClearWidth=1.2)
        assert counts(model, "evac", "5.3.20") == {"fail": 1}, use
