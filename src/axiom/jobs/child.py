"""Job child: `python -m axiom.jobs.child RESULT`, the pickled job on stdin (see runner._run)."""

from __future__ import annotations

import os
import pickle  # noqa: S403 - the parent runner is the only writer
import signal
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path

from axiom.jobs.runner import _child


def _exit_with_parent() -> None:
    if hasattr(os, "getpgrp") and hasattr(os, "killpg") and os.getpgrp() == os.getpid():
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(os.getpid(), signal.SIGKILL)
    os._exit(1)


def _watch_parent(parent_pid: int) -> None:
    while True:
        if os.getppid() != parent_pid:
            _exit_with_parent()
        time.sleep(0.2)


def main() -> None:
    out = Path(sys.argv[1])
    parent_pid = int(sys.argv[2]) if len(sys.argv) > 2 else os.getppid()
    if os.getppid() != parent_pid:
        _exit_with_parent()
    threading.Thread(target=_watch_parent, args=(parent_pid,), name="axiom-parent-watch", daemon=True).start()
    outcome = _child(*pickle.load(sys.stdin.buffer))  # noqa: S301
    partial = out.with_suffix(".part")
    partial.write_bytes(pickle.dumps(outcome))
    os.replace(partial, out)  # the parent sees a whole result or none


if __name__ == "__main__":
    main()
