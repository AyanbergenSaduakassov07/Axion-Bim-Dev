"""Check the files referenced by stored IFC revisions."""

from pathlib import Path
from typing import TypedDict

from sqlalchemy import Engine, select

from axiom.extract import file_sha256
from axiom.repo.tables import revisions


class StoreCheckResult(TypedDict):
    checked: int
    missing: list[str]
    corrupt: list[str]


def check_store(engine: Engine, files_dir: Path, full: bool = False) -> StoreCheckResult:
    """Check each referenced SHA-256 once, even when revisions share a file."""
    sha = revisions.c.file_sha256
    with engine.connect() as conn:
        hashes = conn.scalars(select(sha).distinct().order_by(sha)).all()

    missing, corrupt = [], []
    for digest in hashes:
        path = files_dir / f"{digest}.ifc"
        try:
            if not path.is_file():
                missing.append(digest)
            elif full and file_sha256(path) != digest:
                corrupt.append(digest)
        except FileNotFoundError:
            missing.append(digest)
    return {"checked": len(hashes), "missing": missing, "corrupt": corrupt}
