"""Build the IFC fixtures the web smoke test uploads: `python scripts/e2e_fixtures.py OUT_DIR`."""

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
sys.path.insert(0, str(ROOT))
from clash_factory import build_corpus  # noqa: E402
from factory import build_fixture  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for name in ("rev1", "rev2", "rev3"):
    build_fixture(name, out)
structure, mep, _ = build_corpus()
structure.write(str(out / "clash-structure.ifc"))
mep.write(str(out / "clash-mep.ifc"))

# P22: rev1 re-exported with C1 under a new GlobalId, so the comparison suggests one identity match
import ifcopenshell  # noqa: E402
import ifcopenshell.guid  # noqa: E402

reexport = ifcopenshell.open(str(out / "rev1.ifc"))
c1 = next(e for e in reexport.by_type("IfcColumn") if e.Name == "C1")
c1.GlobalId = ifcopenshell.guid.compress("0" * 31 + "1")
reexport.write(str(out / "rev1-reexport.ifc"))

# P24: an IFC4 duct system with psets, a type, a system and connected ports, for the inspector e2e
from tests.fixtures.domains import duct_system  # noqa: E402

duct_system().write(str(out / "duct-system.ifc"))
