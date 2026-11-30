from time import perf_counter

import pytest

from axiom.extract import extract
from axiom.extract.snapshot import MaterialRef, PropertyValue
from axiom.revision import diff
from axiom.revision.match import suggest, suggest_with_ambiguity


@pytest.fixture
def pair(ifc_path):
    snapshot = extract(ifc_path("clean"))
    template = snapshot.elements[0].model_copy(
        update={
            "object_type": "Standard",
            "container_global_id": "storey",
            "storey_global_id": "storey",
            "materials": (MaterialRef(name="Concrete", kind="IfcMaterial"),),
            "properties": (),
            "tag": None,
            "origin_m": None,
        }
    )

    def element(gid, **fields):
        return template.model_copy(update={"global_id": gid, "name": gid, **fields})

    def snapshots(base, head):
        return tuple(snapshot.model_copy(update={"elements": tuple(elements)}) for elements in (base, head))

    return element, snapshots


def _suggest(old, new):
    return suggest(old, new, diff(old, new))


@pytest.mark.parametrize(
    ("base_fields", "head_fields", "confidence", "reason"),
    [
        ({"tag": "123"}, {"tag": "123"}, 0.60, "tag"),
        ({"origin_m": (0.049, 0, 0)}, {"origin_m": (0.051, 0, 0)}, 0.50, "origin"),
    ],
)
def test_single_shared_lookup_key(pair, base_fields, head_fields, confidence, reason):
    element, snapshots = pair
    old, new = snapshots([element("a", **base_fields)], [element("x", **head_fields)])
    (candidate,) = _suggest(old, new)
    assert (candidate.base_global_id, candidate.head_global_id) == ("a", "x")
    assert candidate.confidence == pytest.approx(confidence)
    assert candidate.reasons == (reason, "object_type", "container", "material")


def test_near_origin_and_property_overlap_can_reach_the_confidence_floor(pair):
    element, snapshots = pair
    property_value = PropertyValue(pset="P", name="A", value=1)
    base = element("a", name="Wall", origin_m=(0.04, 0, 0), properties=(property_value,))
    head = element("x", name="Wall", origin_m=(0.06, 0, 0), object_type="Other")
    assert _suggest(*snapshots([base], [head])) == ()
    head = head.model_copy(update={"properties": (property_value,)})
    (candidate,) = _suggest(*snapshots([base], [head]))
    assert candidate.confidence == pytest.approx(0.50)
    assert candidate.reasons == ("origin_near", "name", "container", "material", "properties:100")


def test_ambiguous_top_two_are_dropped_on_either_side(pair):
    element, snapshots = pair
    one = [element("a", tag="shared")]
    two = [element("x", tag="shared"), element("y", tag="shared")]
    for a, b in ((one, two), (two, one)):
        old, new = snapshots(a, b)
        assert suggest_with_ambiguity(old, new, diff(old, new)) == ((), 1)


def test_excluded_pair_does_not_count_toward_ambiguity(pair):
    element, snapshots = pair
    one = [element("a", tag="shared")]
    two = [element("x", tag="shared"), element("y", tag="shared")]
    for base, head, excluded, remaining in (
        (one, two, ("a", "x"), ("a", "y")),
        (two, one, ("x", "a"), ("y", "a")),
    ):
        old, new = snapshots(base, head)
        (candidate,), ambiguous = suggest_with_ambiguity(
            old, new, diff(old, new), exclude=frozenset({excluded})
        )
        assert (candidate.base_global_id, candidate.head_global_id) == remaining
        assert ambiguous == 0


def test_ambiguous_element_does_not_fall_back_to_a_weaker_partner(pair):
    element, snapshots = pair
    old, new = snapshots(
        [element("a", tag="t", origin_m=(0.0, 0.0, 0.0))],
        [
            element("x", tag="t", origin_m=(0.0, 0.0, 0.0)),
            element("y", tag="t", origin_m=(0.005, 0.0, 0.0)),
            element("z", tag="t", origin_m=(0.03, 0.0, 0.0)),
        ],
    )
    assert suggest_with_ambiguity(old, new, diff(old, new)) == ((), 1)


def test_different_classes_and_uncertain_ids_are_excluded(pair):
    element, snapshots = pair
    base = [element("a", tag="shared"), element("a", tag="shared"), element("b", tag="shared")]
    head = [element("x", tag="shared", ifc_class="IfcDoor")]
    assert _suggest(*snapshots(base, head)) == ()
    assert _suggest(*snapshots(base[:2], [element("x", tag="shared")])) == ()


def test_greedy_pairing_is_one_to_one_and_keeps_a_full_margin(pair):
    element, snapshots = pair
    old, new = snapshots(
        [element("b", tag="shared", object_type="Other"), element("a", tag="shared")],
        [element("x", tag="shared")],
    )
    (candidate,) = _suggest(old, new)
    assert (candidate.base_global_id, candidate.head_global_id) == ("a", "x")


def test_score_clips_and_uses_property_jaccard(pair):
    element, snapshots = pair
    common = {"tag": "shared", "name": "Wall", "origin_m": (0, 0, 0)}
    p1 = PropertyValue(pset="P", name="A", value=1)
    p2 = PropertyValue(pset="P", name="B", value=2)
    old, new = snapshots(
        [element("a", **common, properties=(p1, p2))], [element("x", **common, properties=(p1,))]
    )
    (candidate,) = _suggest(old, new)
    assert candidate.confidence == 1.0
    assert candidate.reasons == (
        "tag", "origin", "name", "object_type", "container", "material", "properties:50"
    )  # fmt: skip


def test_sparse_5000_by_5000_pairing(pair):
    element, snapshots = pair
    old, new = snapshots(
        [element(f"a{i}", tag=f"base{i}", origin_m=(float(i), 0, 0)) for i in range(5000)],
        [element(f"x{i}", tag=f"head{i}", origin_m=(float(i), 0 if i < 25 else 1, 0)) for i in range(5000)],
    )
    d = diff(old, new)
    started = perf_counter()
    assert len(suggest(old, new, d)) == 25
    assert perf_counter() - started < 2
