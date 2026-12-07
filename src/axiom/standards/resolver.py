"""Resolve standards packs for a jurisdiction, object type and stage from standards/index.yaml."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml

RESOLVABLE = ("draft", "verified")  # pending or retired packs are never offered


@dataclass(frozen=True)
class Pack:
    id: str
    version: str
    jurisdiction: str
    object_types: tuple[str, ...]
    stages: tuple[str, ...]
    status: str
    dir: Path
    ids_files: tuple[Path, ...]
    naming: Path | None = None  # ISO 19650 container ID profile (standards/iso19650/)
    title: str = ""  # short display name for labels; falls back to the id
    property_consistency: Path | None = None
    loin: Path | None = None  # ISO 7817-1 level of information need (standards/<pack>/loin.yaml)

    @property
    def draft(self) -> bool:
        return self.status == "draft"

    @property
    def hash(self) -> str:
        """SHA-256 over the pack's IDS files, optional profiles, then sources.yaml, length-prefixed."""
        return pack_digest(self.read_files())

    def read_files(self) -> tuple[tuple[str, bytes], ...]:
        profiles = (self.naming, self.property_consistency, self.loin)
        return tuple(
            (path.name, path.read_bytes())
            for path in (*self.ids_files, *profiles, self.dir / "sources.yaml")
            if path is not None
        )

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"


@dataclass(frozen=True)
class PackRef:
    """What an audit records about a pack it evaluated."""

    id: str
    version: str
    status: str
    sha256: str

    def as_dict(self) -> dict:
        return {"id": self.id, "version": self.version, "status": self.status, "sha256": self.sha256}


def pack_digest(files: Iterable[tuple[str, bytes]]) -> str:
    digest = hashlib.sha256()
    for name, data in files:
        digest.update(f"{name}:{len(data)}:".encode())
        digest.update(data)
    return digest.hexdigest()


def standards_root() -> Path:
    return Path(__file__).resolve().parents[3] / "standards"


def list_packs(root: Path | None = None) -> list[Pack]:
    """Every registered pack, whatever its status."""
    root = root or standards_root()
    index = yaml.safe_load((root / "index.yaml").read_text(encoding="utf-8"))
    packs = []
    for e in index["packs"]:
        folder = root / e["path"]
        packs.append(
            Pack(
                id=e["id"],
                version=str(e["version"]),
                jurisdiction=e["jurisdiction"],
                object_types=tuple(e["object_types"]),
                stages=tuple(e["stages"]),
                status=e["status"],
                dir=folder,
                ids_files=tuple(folder / name for name in e["ids"]),
                naming=folder / e["naming"] if e.get("naming") else None,
                title=e.get("title") or e["id"],
                property_consistency=folder / e["property_consistency"]
                if e.get("property_consistency")
                else None,
                loin=folder / e["loin"] if e.get("loin") else None,
            )
        )
    return packs


def resolve(
    jurisdiction: str | None,
    object_type: str | None,
    stage: str | None = None,
    root: Path | None = None,
) -> list[Pack]:
    """Draft and verified packs for the jurisdiction and object type. `stage` None (revision not staged)
    filters nothing, so no pack is silently dropped."""
    if not jurisdiction or not object_type:
        return []
    return [
        p
        for p in list_packs(root)
        if p.status in RESOLVABLE
        and p.jurisdiction == jurisdiction
        and object_type in p.object_types
        and (stage is None or stage in p.stages)
    ]


def pack_refs(packs: list[Pack]) -> list[PackRef]:
    return [PackRef(p.id, p.version, p.status, p.hash) for p in packs]
