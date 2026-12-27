"""Read domain data from the revision's content-addressed IFC file, parsed in the job child."""

from pathlib import Path

from sqlalchemy import Engine

from axiom import inspect as inspector
from axiom.jobs import isolated
from axiom.services import browse


def inspect_element(
    engine: Engine, files_dir: Path, revision_id: int, global_id: str
) -> inspector.Inspection:
    path = browse.revision_file(engine, files_dir, revision_id)
    return isolated.call("axiom.inspect:inspect_file_element", path, global_id)


def list_systems(engine: Engine, files_dir: Path, revision_id: int) -> list[inspector.System]:
    path = browse.revision_file(engine, files_dir, revision_id)
    return isolated.call("axiom.jobs.tasks:systems", path)


def list_geotechnics(engine: Engine, files_dir: Path, revision_id: int) -> list[inspector.Borehole]:
    path = browse.revision_file(engine, files_dir, revision_id)
    return isolated.call("axiom.jobs.tasks:geotechnics", path)
