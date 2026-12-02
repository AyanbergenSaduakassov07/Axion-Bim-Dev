"""Cross-model consistency inside one project (audit gap G5): do the discipline models share units,
georeferencing and storey levels, and is a base grid present? Pure functions over revision facts.

A difference is reported per model. Nothing here is geometry or clash detection.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations

STOREY_TOLERANCE_M = 0.01  # storeys within this distance are the same level
MODEL_COMPLETENESS_SOURCE = "СП РК 1.02-117-2018 п. 7.2.2"
DECISION_RANK = ("accepted", "accepted_with_comments", "undecided", "rejected")  # best -> worst
EARTH_MEAN_RADIUS_M = 6_371_008.8
MAP_AXES = ("eastings", "northings", "orthogonal_height")
GEOREF_EVIDENCE_FIELDS = {"rotation_deg", "ref_elevation", "map_unit_scale"}
GEOREF_TRANSLATION_TOLERANCE_M = 0.001
GEOREF_AXIS_SCALE_TOLERANCE = 1e-9
SITE_DEFAULT_TOLERANCE_DEG = 0.05
# (latitude, longitude) an exporter writes when nobody set the site: Revit's Boston default and the
# value a Revit export of the Norwegian pilot hospital carried (pilot P10), and the Abu Dhabi default
# seen on the Schependomlaan utilities model (DECISIONS D-58). Exactly 0/0 is also treated as unset.
SITE_DEFAULTS = ((42.3584, -71.0598), (42.41, -71.26), (24.47, 54.42))


@dataclass(frozen=True)
class ModelFacts:
    name: str
    length_unit: str | None
    georef: dict | None
    storeys: tuple[tuple[str | None, float | None], ...]  # (name, elevation in metres)
    has_grid_axes: bool | None = None


def worst_decision(decisions: list[str | None]) -> str:
    """Project decision = worst model decision. A model with no audited delivery leaves it undecided."""
    if not decisions:
        return "undecided"
    return max((d or "undecided" for d in decisions), key=DECISION_RANK.index)


def check(models: list[ModelFacts], *, undelivered: tuple[str, ...] = ()) -> list[dict]:
    storeys = _storeys(models)
    return [
        _same("length_unit", models, lambda m: m.length_unit),
        _georef(models),
        _site_coordinates(models),
        storeys,
        _base_grid(models, undelivered, storeys["status"] == "warning"),
    ]


def _result(name: str, status: str, actual: dict) -> dict:
    return {"check": name, "status": status, "actual": actual}


def _same(name: str, models: list[ModelFacts], value) -> dict:
    actual = {m.name: value(m) for m in models}
    known = [v for v in actual.values() if v is not None]
    if len(models) < 2 or not known:
        return _result(name, "not_evaluated", actual)
    same = len(known) == len(models) and all(v == known[0] for v in known)
    return _result(name, "pass" if same else "fail", actual)


def _georef(models: list[ModelFacts]) -> dict:
    """Map conversions that differ beyond tolerance place the models apart: fail. Anything weaker cannot be
    verified, so it is a warning, not a pass: a model without a map conversion next to one that has it, or
    differing IfcSite locations (approximate metadata, often a tool default; it does not move coordinates)."""
    actual = {m.name: m.georef for m in models}
    conversions = [values for values in actual.values() if values is not None and "eastings" in values]
    if len(models) < 2:
        status = "not_evaluated"
    elif not conversions:
        status = _same("georeferencing", models, _verdict_georef)["status"]
        if status == "fail":
            status = "warning"
    elif any(not _georef_map_same(a, b) for a, b in combinations(conversions, 2)):
        status = "fail"
    else:
        status = "pass" if len(conversions) == len(models) else "warning"
    return {**_result("georeferencing", status, actual), "offsets": _georef_offsets(actual)}


def looks_like_default_site(georef: dict | None) -> bool:
    """True for an IfcSite lat/long within 0.05 degrees of a known exporter default, or exactly 0/0."""
    if georef is None or not _valid_site(georef):
        return False
    lat, lon = georef["ref_latitude"], georef["ref_longitude"]
    if lat == 0 and lon == 0:
        return True
    return any(
        abs(lat - d_lat) <= SITE_DEFAULT_TOLERANCE_DEG and abs(lon - d_lon) <= SITE_DEFAULT_TOLERANCE_DEG
        for d_lat, d_lon in SITE_DEFAULTS
    )


def _site_coordinates(models: list[ModelFacts]) -> dict:
    """Site coordinates that look like an exporter default place the model in the wrong city unnoticed."""
    sited = [m for m in models if m.georef is not None and _valid_site(m.georef)]
    flagged = {
        m.name: f"{m.georef['ref_latitude']}, {m.georef['ref_longitude']}"
        for m in sited
        if looks_like_default_site(m.georef)
    }
    status = "warning" if flagged else ("pass" if sited else "not_evaluated")
    return _result("site_coordinates", status, flagged)


def _georef_map_same(left: dict, right: dict) -> bool:
    if left.get("crs") != right.get("crs") or not _georef_close(
        left.get("scale"), right.get("scale"), GEOREF_AXIS_SCALE_TOLERANCE
    ):
        return False
    # Legacy snapshots recorded the angle only, so compare raw components when both snapshots have them.
    for key in ("x_axis_abscissa", "x_axis_ordinate"):
        if (
            key in left
            and key in right
            and not _georef_close(left[key], right[key], GEOREF_AXIS_SCALE_TOLERANCE)
        ):
            return False

    left_unit, right_unit = left.get("map_unit_scale", 1.0), right.get("map_unit_scale", 1.0)
    if not all(_finite_number(unit) and unit > 0 for unit in (left_unit, right_unit)):
        return False
    for key in MAP_AXES:
        a, b = left.get(key), right.get(key)
        if _finite_number(a) and _finite_number(b):
            if not _georef_close(a * left_unit, b * right_unit, GEOREF_TRANSLATION_TOLERANCE_M):
                return False
        elif a is not None or b is not None:
            return False
    return True


def _georef_close(left: float | None, right: float | None, tolerance: float) -> bool:
    if left is None or right is None:
        return left is right
    # Add the tolerance at the coordinate's precision to include the exact boundary at large northings.
    return _finite_number(left) and _finite_number(right) and max(left, right) <= min(left, right) + tolerance


def _verdict_georef(model: ModelFacts) -> dict | None:
    return {k: v for k, v in (model.georef or {}).items() if k not in GEOREF_EVIDENCE_FIELDS} or None


def _georef_offsets(actual: dict[str, dict | None]) -> dict[str, dict | None]:
    groups: dict[tuple[str, str | None], list[tuple[str, dict]]] = {}
    for name, georef in sorted(actual.items()):
        if georef is None:
            continue
        if all(_finite_number(georef.get(axis)) for axis in MAP_AXES):
            scale = georef.get("map_unit_scale", 1.0)
            if _finite_number(scale) and scale > 0:
                groups.setdefault(("map", georef.get("crs")), []).append((name, georef))
        elif _valid_site(georef):
            groups.setdefault(("site", None), []).append((name, georef))

    offsets: dict[str, dict | None] = dict.fromkeys(actual)
    for (kind, _), members in groups.items():
        if len(members) < 2:
            continue
        _, base = members[0]
        for name, georef in members:
            offsets[name] = (
                _map_offset(base, georef) if kind == "map" else {"horizontal_m": _site_distance(base, georef)}
            )
    return offsets


def _finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _map_offset(base: dict, georef: dict) -> dict:
    # Legacy snapshots lack the target CRS unit and use the existing metre convention.
    base_scale, scale = base.get("map_unit_scale", 1.0), georef.get("map_unit_scale", 1.0)
    east, north, height = (georef[axis] * scale - base[axis] * base_scale for axis in MAP_AXES)
    base_rotation, rotation = base.get("rotation_deg"), georef.get("rotation_deg")
    delta_rotation = None
    if _finite_number(base_rotation) and _finite_number(rotation):
        delta_rotation = (rotation - base_rotation + 180) % 360 - 180
    return {
        "dE_m": east,
        "dN_m": north,
        "dH_m": height,
        "horizontal_m": math.hypot(east, north),
        "rotation_deg": delta_rotation,
    }


def _valid_site(georef: dict) -> bool:
    latitude, longitude = georef.get("ref_latitude"), georef.get("ref_longitude")
    return (
        _finite_number(latitude)
        and _finite_number(longitude)
        and abs(latitude) <= 90
        and abs(longitude) <= 180
    )


def _site_distance(base: dict, georef: dict) -> float:
    lat1, lat2 = math.radians(base["ref_latitude"]), math.radians(georef["ref_latitude"])
    dlon = math.radians(georef["ref_longitude"] - base["ref_longitude"])
    haversine = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_MEAN_RADIUS_M * math.asin(math.sqrt(min(1.0, haversine)))


def _storeys(models: list[ModelFacts]) -> dict:
    """Levels of one model that no other model has within tolerance. Different storey sets can be
    legitimate (a structural model with a foundation level), so a mismatch is a warning, not a fail."""
    levels = {m.name: sorted({e for _, e in m.storeys if e is not None}) for m in models}
    with_levels = [n for n, v in levels.items() if v]
    if len(with_levels) < 2:
        return _result("storey_elevations", "not_evaluated", levels)
    unmatched = {
        n: [e for e in levels[n] if not all(_has_level(levels[o], e) for o in with_levels if o != n)]
        for n in with_levels
    }
    status = "warning" if any(unmatched.values()) else "pass"
    return _result("storey_elevations", status, unmatched if status == "warning" else levels)


def _has_level(levels: list[float], elevation: float) -> bool:
    return any(max(e, elevation) <= min(e, elevation) + STOREY_TOLERANCE_M for e in levels)


def _base_grid(models: list[ModelFacts], undelivered: tuple[str, ...], levels_differ: bool) -> dict:
    """Report available grid and level evidence as an advisory project check."""
    actual = {
        m.name: {
            "has_grid_axes": m.has_grid_axes,
            "storeys": [{"name": name, "elevation_m": elevation} for name, elevation in m.storeys],
        }
        for m in models
    }
    reasons = []
    if not any(m.has_grid_axes for m in models):
        reasons.append("No model provides an IfcGrid with tagged U and V axes.")
    if any(e is None for m in models for _, e in m.storeys):
        reasons.append("Some storeys are missing elevations.")
    elif levels_differ:
        reasons.append("Storey elevations differ between models.")
    status = "warning" if reasons else "pass"
    return {
        **_result("base_grid", status, {**actual, **dict.fromkeys(undelivered)}),
        "source": MODEL_COMPLETENESS_SOURCE,
        "reasons": reasons,
    }


def model_sections(required: list[str], actual: dict[str, str | None]) -> dict:
    """Advisory section coverage from project model tags (п. 7.2.2, second bullet)."""
    if not required:
        return {**_result("model_sections", "not_evaluated", actual), "source": MODEL_COMPLETENESS_SOURCE}
    tagged = set(actual.values())
    missing = [code for code in required if code not in tagged]
    untagged = [name for name, code in actual.items() if code is None]
    return {
        **_result("model_sections", "warning" if missing or untagged else "pass", actual),
        "source": MODEL_COMPLETENESS_SOURCE,
        "missing_sections": missing,
        "untagged_models": untagged,
    }
