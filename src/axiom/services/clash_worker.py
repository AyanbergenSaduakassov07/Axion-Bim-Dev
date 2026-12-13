"""Isolated clash worker: `python -m axiom.services.clash_worker` checks a batch of model pairs.

Reads a pickled WorkerRequest on stdin and writes one pickled (status, value) per pair to the original
stdout. Anything else written to stdout (native libraries) goes to stderr instead.
"""

from __future__ import annotations

import logging
import os
import pickle  # noqa: S403 - the parent clash service is the only writer
import sys
import traceback
from collections.abc import Iterator

import ifcopenshell

from axiom.clash import mesh_cache
from axiom.services.clash import NotEvaluated, PairJob, PairResponse, _empty_side_reason, pair_rows

log = logging.getLogger(__name__)


def handle(
    anchors: tuple[int, ...],
    groups: list[tuple[int | None, list[PairJob]]],
    paths: dict[int, str],
    revision_ids: dict[int, int],
) -> Iterator[PairResponse]:
    files = {model: ifcopenshell.open(paths[model]) for model in anchors}
    reasons = {model: _empty_side_reason(file) for model, file in files.items()}
    with mesh_cache() as meshes:
        for partner, jobs in groups:
            if partner is not None:
                files[partner] = ifcopenshell.open(paths[partner])
                reasons[partner] = _empty_side_reason(files[partner])
            for job in jobs:
                outcome = pair_rows(files[job.a_model], files[job.b_model], job, revision_ids)
                yield outcome, (reasons[job.a_model], reasons[job.b_model])
            if partner is not None:
                meshes.pop(id(files[partner]), None)
                del files[partner], reasons[partner]


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # stray native prints must not corrupt the pickled response
    try:
        for result in handle(*pickle.load(sys.stdin.buffer)):  # noqa: S301
            pickle.dump(("ok", result), out)
            out.flush()
    except NotEvaluated as e:
        pickle.dump(("not_evaluated", str(e)), out)
    except Exception:  # every failure goes back to the parent as text
        log.exception("clash worker failed")
        pickle.dump(("error", traceback.format_exc()[-2000:]), out)
    out.close()


if __name__ == "__main__":
    main()
