"""Canonical encoding for audit log integrity checks."""

import json
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

_FIELDS = ("id", "user_id", "method", "path", "project_id", "status", "action", "detail")


def entry_digest(entry: Mapping[str, Any], previous_hash: str | None) -> str:
    timestamp: datetime = entry["at"]
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    values = [previous_hash, timestamp.astimezone(UTC).isoformat(), *(entry[key] for key in _FIELDS)]
    return sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def verify_chain(entries: Iterable[Mapping[str, Any]]) -> bool:
    """Verify the complete unfiltered export in ascending ID order."""
    previous = None
    for entry in entries:
        if entry["previous_hash"] != previous or entry["entry_hash"] != entry_digest(entry, previous):
            return False
        previous = entry["entry_hash"]
    return True
