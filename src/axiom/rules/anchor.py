"""Identity anchors that survive a re-export.

STEP ids shift on every export, and exporters (Revit) regenerate the GlobalIds of property sets, quantity sets
and relationships. Only object GlobalIds are stable, so a finding on anything else is anchored on the objects
it attaches to, or on its content.
"""

import hashlib
from collections.abc import Iterable

from ifcopenshell import entity_instance
from ifcopenshell.ifcopenshell_wrapper import schema_by_name

FINGERPRINT_DEPTH = 3  # deep enough to tell points/profiles apart, shallow enough for 10^5 findings
_SKIPPED = frozenset({"GlobalId", "OwnerHistory"})
# Lists whose order carries no meaning and that Revit reorders between exports.
_UNORDERED = frozenset({("IfcMaterialList", "Materials")})


class Anchors:
    """Per-audit memo; `key(inst)` is the identity slot for a finding on `inst`."""

    def __init__(self) -> None:
        self._memo: dict[tuple[int, int], str] = {}

    def key(self, inst: entity_instance | None) -> str | None:
        if inst is None:
            return None
        if inst.is_a("IfcObjectDefinition"):
            return self._object(inst)
        if inst.is_a("IfcRoot") and (owners := _owner_objects(inst)):
            tokens = sorted(self._object(owner) for owner in owners)
            return f"{inst.is_a()}:{getattr(inst, 'Name', None) or ''}:{_digest(','.join(tokens))}"
        return f"fp:{self.fingerprint(inst)}"

    def _object(self, obj: entity_instance) -> str:
        # Revit re-GUIDs some openings on export; the voided host and the placement are stable.
        hosts = sorted(r.RelatingBuildingElement.GlobalId for r in getattr(obj, "VoidsElements", None) or ())
        if obj.is_a("IfcOpeningElement") and hosts and obj.ObjectPlacement is not None:
            return f"{','.join(hosts)}/{self.fingerprint(obj.ObjectPlacement)}"
        return obj.GlobalId or f"fp:{self.fingerprint(obj)}"  # some exporters write $ for GlobalId

    def fingerprint(self, inst: entity_instance, depth: int = FINGERPRINT_DEPTH) -> str:
        memo = (inst.id(), depth)
        if memo not in self._memo:
            parts = [inst.is_a()]
            for i in range(len(inst)):  # pyright: ignore[reportArgumentType]
                name = inst.attribute_name(i)
                if name in _SKIPPED:
                    continue
                raw = inst[i]
                if (inst.is_a(), name) in _UNORDERED and isinstance(raw, tuple):
                    value = "(" + ",".join(sorted(self._value(v, depth) for v in raw)) + ")"
                else:
                    value = self._value(raw, depth)
                parts.append(f"{name}={value}")
            self._memo[memo] = _digest("|".join(parts))
        return self._memo[memo]

    def _value(self, value: object, depth: int) -> str:
        if isinstance(value, entity_instance):
            if value.is_a("IfcObjectDefinition") and value.GlobalId:
                return value.GlobalId
            if value.id() == 0:  # inline typed value, e.g. IfcLabel('x')
                return f"{value.is_a()}({self._value(value.wrappedValue, depth)})"
            return self.fingerprint(value, depth - 1) if depth > 0 else value.is_a()
        if isinstance(value, tuple):
            return "(" + ",".join(self._value(v, depth) for v in value) + ")"
        if isinstance(value, float):
            return format(value, ".9g")
        return repr(value)


def object_owners(inst: entity_instance) -> list[str]:
    """Sorted GlobalIds of the objects a non-object root (set, relationship) belongs to."""
    return sorted({owner.GlobalId for owner in _owner_objects(inst)})


def _owner_objects(inst: entity_instance) -> set[entity_instance]:
    if inst.is_a("IfcRelationship"):
        # The relating side only: adding a wall to a storey must not re-key the containment.
        relating = _object_refs(
            v for k, v in inst.get_info(recursive=False).items() if k.startswith("Relating")
        )
        return relating or _object_refs(inst)
    schema, cls = inst.is_a(True).split(".")
    inverses = schema_by_name(schema).declaration_by_name(cls).as_entity().all_inverse_attributes()
    # shortcut: a set shared by several objects re-keys when one joins; Revit writes one set per object.
    return _object_refs(
        value
        for attr in inverses
        for rel in getattr(inst, attr.name()) or ()
        if rel.is_a("IfcRelationship")
        for value in rel
    )


def _object_refs(values: Iterable[object]) -> set[entity_instance]:
    return {
        ref
        for value in values
        for ref in (value if isinstance(value, tuple) else (value,))
        if isinstance(ref, entity_instance) and ref.is_a("IfcObjectDefinition") and ref.GlobalId
    }


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:16]  # noqa: S324 - identity, not security
