"""Measure the known-answer clash corpus: uv run python -m scripts.clash_corpus_report."""

import argparse
import json
import logging
import sys
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.fixtures.clash_corpus import Case, Pair, build_cases, evaluate, score  # noqa: E402

log = logging.getLogger(__name__)


def _metrics(observed: Iterable[tuple[Case, set[Pair]]]) -> dict[str, int | float]:
    measured = score((case.expected, actual) for case, actual in observed)
    return {**asdict(measured), "precision": measured.precision, "recall": measured.recall}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, metavar="PATH", help="also write metrics and mismatches as JSON")
    args = parser.parse_args()
    observed = [(case, set(evaluate(case))) for case in build_cases()]
    modes = dict.fromkeys(case.mode for case, _ in observed)
    rows = {
        mode: _metrics((case, actual) for case, actual in observed if case.mode == mode) for mode in modes
    }
    overall = _metrics(observed)
    sys.stdout.write("| Mode | Cases | TP | FP | FN | Precision | Recall |\n")
    sys.stdout.write("| --- | ---: | ---: | ---: | ---: | ---: | ---: |\n")
    for mode, row in (*rows.items(), ("Overall", overall)):
        sys.stdout.write(
            f"| {mode} | {row['cases']} | {row['tp']} | {row['fp']} | {row['fn']} "
            f"| {row['precision']:.4f} | {row['recall']:.4f} |\n"
        )
    if args.json is not None:
        mismatches = [
            {
                "case": case.name,
                "false_positives": sorted(actual - case.expected),
                "false_negatives": sorted(case.expected - actual),
            }
            for case, actual in observed
            if actual != case.expected
        ]
        report = {"modes": rows, "overall": overall, "mismatches": mismatches}
        try:
            args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            log.error("Cannot write clash corpus report to %s: %s", args.json, exc)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
