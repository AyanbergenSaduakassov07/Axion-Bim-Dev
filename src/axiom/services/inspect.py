"""Read domain data from the revision's content-addressed IFC file."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from threading import Lock

import ifcopenshell
from sqlalchemy import Engine

from axiom import inspect as inspector
from axiom.services import browse

_read_lock = Lock()


@lru_cache(maxsize=1)
def _open(path: Path) -> ifcopenshell.file:
    return ifcopenshell.open(path)


@contextmanager
def _revision_ifc(engine: Engine, files_dir: Path, revision_id: int) -> Iterator[ifcopenshell.file]:
    path = browse.revision_file(engine, files_dir, revision_id)
    # Serialize access to the cached native file and avoid duplicate opens on cache misses.
    with _read_lock:
        yield _open(path.resolve())


def inspect_element(
    engine: Engine, files_dir: Path, revision_id: int, global_id: str
) -> inspector.Inspection:
    with _revision_ifc(engine, files_dir, revision_id) as ifc:
        return inspector.inspect_element(ifc, global_id)


def list_systems(engine: Engine, files_dir: Path, revision_id: int) -> list[inspector.System]:
    with _revision_ifc(engine, files_dir, revision_id) as ifc:
        return inspector.list_systems(ifc)


def list_geotechnics(engine: Engine, files_dir: Path, revision_id: int) -> list[inspector.Borehole]:
    with _revision_ifc(engine, files_dir, revision_id) as ifc:
        return inspector.list_geotechnics(ifc)
