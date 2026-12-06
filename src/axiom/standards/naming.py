"""ISO 19650-2 information container ID check against a naming profile (P23 wave 6, T26).

ISO 19650-2 §5.1.7 asks for a unique ID built from an agreed convention of delimited
fields; the codes come from a national annex or the project's information standard. A profile
(standards/iso19650/*.yaml) states them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePath

import yaml

_CHARS = {"alnum": str.isalnum, "alpha": str.isalpha, "digit": str.isdigit}


@dataclass(frozen=True)
class FieldResult:
    field: str
    value: str | None
    status: str  # pass | fail | warning | insufficient_data
    message: str
    table: str | None = None


def load_profile(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _strip_extension(name: str) -> str:
    suffix = PurePath(name).suffix
    return name[: -len(suffix)] if suffix[1:].isalpha() else name


def _check_field(spec: dict, value: str) -> FieldResult:
    name, table = spec["name"], spec.get("table")
    lo, hi = spec["min"], spec["max"]
    if not lo <= len(value) <= hi:
        size = f"{lo}" if lo == hi else f"{lo}–{hi}"
        return FieldResult(name, value, "fail", f"{len(value)} characters, expected {size}", table)
    if not _CHARS[spec["chars"]](value) or not value.isascii():
        return FieldResult(name, value, "fail", f"expected {spec['chars']} characters", table)
    codes = spec.get("codes")
    if codes and value not in codes:
        closed = spec.get("closed", True)
        return FieldResult(
            name, value, "fail" if closed else "warning", f"not in the profile's list ({table})", table
        )
    return FieldResult(name, value, "pass", "ok", table)


def check_container_id(name: str, profile: dict) -> list[FieldResult]:
    """One result per profile field plus one for the field count. Pure; the file extension is ignored."""
    fields = profile["fields"]
    parts = _strip_extension(name).split(profile["delimiter"])
    count_ok = len(parts) == len(fields)
    results = [
        FieldResult(
            "fields",
            str(len(parts)),
            "pass" if count_ok else "fail",
            "ok"
            if count_ok
            else f"{len(parts)} fields split on '{profile['delimiter']}', expected {len(fields)}",
        )
    ]
    if not count_ok:
        return results
    return results + [_check_field(spec, value) for spec, value in zip(fields, parts, strict=True)]


def suitability_spec(code: str, profile: dict) -> dict | None:
    return next(
        (entry for pattern, entry in profile.get("suitability", {}).items() if re.fullmatch(pattern, code)),
        None,
    )


def check_status_codes(suitability: str | None, revision_code: str | None, profile: dict) -> FieldResult:
    """Evaluate the code pair using the CDE state assigned by the profile."""
    suitability = (suitability or "").strip()
    revision_code = (revision_code or "").strip()
    labels = {"suitability": "suitability code", "revision_code": "revision code"}
    missing = [field for field, value in zip(labels, (suitability, revision_code), strict=True) if not value]
    if missing:
        field = missing[0] if len(missing) == 1 else "codes"
        return FieldResult(
            field, None, "insufficient_data", "Missing " + " and ".join(labels[f] for f in missing)
        )
    spec = suitability_spec(suitability, profile)
    if spec is None:
        return FieldResult("suitability", suitability, "warning", f"Unknown suitability code {suitability}")
    if spec.get("withdrawn"):
        message = f"Suitability code {suitability} was withdrawn; use {spec['replacement']}."
        return FieldResult("suitability", suitability, "warning", message, spec["table"])
    if spec.get("deprecated"):
        return FieldResult(
            "suitability",
            suitability,
            "warning",
            f"Suitability code {suitability} is deprecated.",
            spec["table"],
        )
    state = spec["state"]
    revision = profile["revision"][state]
    if not re.fullmatch(revision["pattern"], revision_code):
        message = f"Expected {revision['example']} for the {state} state ({suitability})."
        return FieldResult("revision_code", revision_code, "warning", message, revision["table"])
    return FieldResult("codes", None, "pass", "ok")
