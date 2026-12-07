"""Compare a TIDP/MIDP CSV with the latest deliveries of a project's models."""

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from io import StringIO
from typing import Literal

from axiom.standards import standards_root
from axiom.standards.naming import load_profile, suitability_spec

_COLUMNS = ("container", "suitability", "due_stage")
_PROFILE = standards_root() / "iso19650" / "uk-na-guidance.yaml"
type DeliveredContainer = tuple[str, str | None, str | None, str | None]
Issue = Literal["delivered", "missing", "suitability_unmet", "no_suitability", "unplanned", "duplicate"]
Status = Literal["pass", "fail", "not_evaluated"]
_STATUS: dict[Issue, Status] = {"delivered": "pass", "no_suitability": "not_evaluated"}


@dataclass(frozen=True)
class PlanRow:
    container: str
    suitability: str | None
    due_stage: str | None


@dataclass(frozen=True)
class PlanResult:
    container: str
    issue: Issue
    status: Status
    expected: str | None
    actual: str | None


def parse_plan(text: str) -> list[PlanRow]:
    """Read a CSV with the three plan columns. Only the container value is required."""
    reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    rows = []
    try:
        header = [value.strip() for value in next(reader, [])]
        if sorted(header) != sorted(_COLUMNS):
            raise ValueError(f"delivery plan line 1: invalid header, expected {','.join(_COLUMNS)}")
        for fields in reader:
            if not fields:
                continue
            line = reader.line_num
            if len(fields) != len(_COLUMNS):
                raise ValueError(f"delivery plan line {line}: expected {len(_COLUMNS)} fields")
            cells = dict(zip(header, (field.strip() for field in fields), strict=True))
            if not cells["container"]:
                raise ValueError(f"delivery plan line {line}: container is empty")
            rows.append(PlanRow(cells["container"], cells["suitability"] or None, cells["due_stage"] or None))
    except csv.Error as exc:
        raise ValueError(f"delivery plan line {reader.line_num}: {exc}") from exc
    return rows


def _meets_suitability(expected: str, actual: str, profile: dict, bep_order: tuple[str, ...]) -> bool:
    # a BEP order (lowest first) ranks codes inside one CDE state; without it S2 meets a planned S4
    codes = [code.casefold() for code in bep_order]
    if expected.casefold() in codes and actual.casefold() in codes:
        return codes.index(actual.casefold()) >= codes.index(expected.casefold())
    order = profile.get("state_order")
    if not order:
        return expected == actual
    required = (suitability_spec(expected, profile) or {}).get("state")
    found = (suitability_spec(actual, profile) or {}).get("state")
    return required in order and found in order and order.index(found) >= order.index(required)


def _container_key(name: str) -> str:
    return name.strip().casefold()


def check_plan(
    rows: list[PlanRow],
    delivered: list[DeliveredContainer],
    *,
    profile: dict | None = None,
    suitability_order: tuple[str, ...] = (),
) -> list[PlanResult]:
    """Compare container presence and suitability. Stage and revision code are contextual metadata.

    suitability_order is the BEP's code order, lowest first; codes outside it fall back to CDE state order.
    """
    profile = load_profile(_PROFILE) if profile is None else profile
    models: dict[str, list[str | None]] = defaultdict(list)
    for name, suitability, _, _ in delivered:
        models[_container_key(name)].append((suitability or "").strip() or None)
    planned = Counter(_container_key(row.container) for row in rows)
    results = []
    for row in rows:
        key = _container_key(row.container)
        codes = models.get(key, [])
        expected = row.suitability
        actual = codes[0] if len(codes) == 1 else None
        issue: Issue
        if planned[key] > 1 or len(codes) > 1:
            issue = "duplicate"
        elif not codes:
            issue = "missing"
        elif expected is None:
            issue = "delivered"
        elif actual is None:
            issue = "no_suitability"
        elif _meets_suitability(expected, actual, profile, suitability_order):
            issue = "delivered"
        else:
            issue = "suitability_unmet"
        results.append(PlanResult(row.container, issue, _STATUS.get(issue, "fail"), expected, actual))
    results.extend(
        PlanResult(name, "unplanned", "fail", None, (suitability or "").strip() or None)
        for name, suitability, _, _ in delivered
        if _container_key(name) not in planned
    )
    return results
