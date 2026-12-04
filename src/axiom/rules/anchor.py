"""Identity anchors that survive a re-export.

STEP ids shift on every export, and exporters (Revit) regenerate the GlobalIds of property sets, quantity sets
and relationships. Only object GlobalIds are stable, so a finding on anything else is anchored on the objects
it attaches to, or on its content.
"""

import hashlib

from ifcopenshell import entity_instance, file

FINGERPRINT_DEPTH = 3  # deep enough to tell points/profiles apart, shallow enough for 10^5 findings
_SKIPPED = frozenset({"GlobalId", "OwnerHistory"})


class Anchors:
    """Per-audit memo; `key(inst)` is the identity slot for a finding on `inst`."""

    def __init__(self, model: file) -> None:
        self.model = model
        self._memo: dict[tuple[int, int], str] = {}

    def key(self, inst: entity_instance | None) -> str | None:
        if inst is None:
            return None
        if inst.is_a("IfcObjectDefinition"):
            return inst.GlobalId
        if inst.is_a("IfcRoot") and (owners := self._owners(inst)):
            return f"{inst.is_a()}:{getattr(inst, 'Name', None) or ''}:{_digest(','.join(owners))}"
        return f"fp:{self.fingerprint(inst)}"

    def _owners(self, inst: entity_instance) -> list[str]:
        rels = [inst] if inst.is_a("IfcRelationship") else self.model.get_inverse(inst)
        return sorted(
            {
                ref.GlobalId
                for rel in rels
                if rel.is_a("IfcRelationship")
                for value in rel
                for ref in (value if isinstance(value, tuple) else (value,))
                if isinstance(ref, entity_instance) and ref.is_a("IfcObjectDefinition")
            }
        )

    def fingerprint(self, inst: entity_instance, depth: int = FINGERPRINT_DEPTH) -> str:
        memo = (inst.id(), depth)
        if memo not in self._memo:
            parts = [inst.is_a()]
            for i in range(len(inst)):  # pyright: ignore[reportArgumentType]
                name = inst.attribute_name(i)
                if name not in _SKIPPED:
                    parts.append(f"{name}={self._value(inst[i], depth)}")
            self._memo[memo] = _digest("|".join(parts))
        return self._memo[memo]

    def _value(self, value: object, depth: int) -> str:
        if isinstance(value, entity_instance):
            if value.is_a("IfcObjectDefinition"):
                return value.GlobalId
            if value.id() == 0:  # inline typed value, e.g. IfcLabel('x')
                return f"{value.is_a()}({self._value(value.wrappedValue, depth)})"
            return self.fingerprint(value, depth - 1) if depth > 0 else value.is_a()
        if isinstance(value, tuple):
            return "(" + ",".join(self._value(v, depth) for v in value) + ")"
        if isinstance(value, float):
            return format(value, ".9g")
        return repr(value)


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:16]  # noqa: S324 - identity, not security
