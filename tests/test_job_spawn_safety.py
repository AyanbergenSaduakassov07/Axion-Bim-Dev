"""Starting a child after PROJ opened proj.db must not fork: PROJ's atfork handler segfaults macOS.

The handler closes its SQLite handles in the forked child, SQLite logs through os_log, and os_log is
not fork-safe: the child died with exit -11 before exec. A private copy of proj.db makes it certain.
"""

import subprocess
import sys
from pathlib import Path

SCRIPT = """
import shutil, sys, threading
from pathlib import Path

import pyproj

from axiom.batch import run_batch
from tests.test_batch import _worker
from axiom.config import Settings
from axiom.conformance import validate_file
from axiom.jobs.runner import _run
from axiom.services import clash

tmp, ifc = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copy(Path(pyproj.datadir.get_data_dir()) / "proj.db", tmp / "proj.db")
pyproj.datadir.set_data_dir(str(tmp))
pyproj.CRS.from_epsg(32642).to_wkt()
settings = Settings(data_dir=tmp, db_url="")

def spawn_all():  # the job runner and the clash pool both start children from a thread
    print("job", _run("tests.jobkinds:echo", {"x": 1}, settings))
    print("clash", clash._run_worker(((), [], {}, {}), pair_finished=lambda: None))
    print("validator", validate_file(ifc, timeout_s=60).status)
    (tmp / "accepted.ifc").touch()
    print("batch", run_batch(tmp, tmp / "out", _worker))

thread = threading.Thread(target=spawn_all)
thread.start()
thread.join()
"""


def test_children_start_after_proj_was_used(tmp_path, ifc_path):
    run = subprocess.run(  # isolated: the PROJ data dir is process-global
        [sys.executable, "-c", SCRIPT, str(tmp_path), str(ifc_path("clean"))],
        cwd=Path(__file__).parents[1],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        close_fds=False,  # this test process may have PROJ loaded itself
    )
    assert run.stdout.splitlines() == [
        "job ({'echo': 1}, None, None)",
        "clash []",
        "validator completed",
        "batch 0",
    ], run.stderr
