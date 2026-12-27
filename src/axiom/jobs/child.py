"""Job child: `python -m axiom.jobs.child RESULT`, the pickled job on stdin (see runner._run)."""

from __future__ import annotations

import os
import pickle  # noqa: S403 - the parent runner is the only writer
import sys
from pathlib import Path

from axiom.jobs.runner import _child


def main() -> None:
    out = Path(sys.argv[1])
    outcome = _child(*pickle.load(sys.stdin.buffer))  # noqa: S301
    partial = out.with_suffix(".part")
    partial.write_bytes(pickle.dumps(outcome))
    os.replace(partial, out)  # the parent sees a whole result or none


if __name__ == "__main__":
    main()
