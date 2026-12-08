"""Isolated clash worker: `python -m axiom.services.clash_worker` checks one model pair (G-32).

Reads a pickled (a_path, b_path, PairJob, revision_ids) on stdin and writes a pickled (status, value)
to the original stdout; anything else written to stdout (native libraries) goes to stderr instead.
"""

from __future__ import annotations

import logging
import os
import pickle  # noqa: S403 - the parent clash service is the only writer
import sys
import traceback

import ifcopenshell

from axiom.clash import mesh_cache
from axiom.services.clash import NotEvaluated, PairJob, _empty_side_reason, pair_rows

log = logging.getLogger(__name__)


def handle(a_path: str, b_path: str, job: PairJob, revision_ids: dict[int, int]) -> tuple[str, object]:
    a_file = ifcopenshell.open(a_path)
    b_file = a_file if job.a_model == job.b_model else ifcopenshell.open(b_path)
    reasons = (_empty_side_reason(a_file), _empty_side_reason(b_file))
    try:
        with mesh_cache():
            return "ok", (pair_rows(a_file, b_file, job, revision_ids), reasons)
    except NotEvaluated as e:
        return "not_evaluated", str(e)


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # stray native prints must not corrupt the pickled response
    try:
        response = handle(*pickle.load(sys.stdin.buffer))  # noqa: S301
    except Exception:  # every failure goes back to the parent as text
        log.exception("clash worker failed")
        response = ("error", traceback.format_exc()[-2000:])
    pickle.dump(response, out)
    out.close()


if __name__ == "__main__":
    main()
