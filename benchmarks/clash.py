"""Run from the repository root with `uv run python -m benchmarks.clash`."""

from __future__ import annotations

import platform
import sys
from math import comb
from pathlib import Path
from time import perf_counter

import ifcopenshell

from axiom.clash import ENGINES, Engine
from tests.fixtures.clash_factory import build_corpus, build_grid, load_labels
from tests.fixtures.factory import stable_guid

TOLERANCE_M = 0.010
GRID_CELLS = (64, 512)
RESULTS = Path(__file__).with_name("RESULTS-clash.md")
type Pair = tuple[str, str]


def _measure(engine: Engine, a: ifcopenshell.file, b: ifcopenshell.file) -> tuple[set[Pair], float]:
    start = perf_counter()
    hits = engine(a, b, TOLERANCE_M)
    elapsed = perf_counter() - start
    return {(hit.a, hit.b) for hit in hits}, elapsed


def _row(
    dataset: str,
    name: str,
    elements: int,
    pairs: int,
    *,
    expected: set[Pair] | set[str],
    actual: set[Pair] | set[str],
    seconds: float,
) -> str:
    tp = len(expected & actual)
    fp = len(actual - expected)
    fn = len(expected - actual)
    tn = pairs - tp - fp - fn
    precision = f"{tp / (tp + fp):.3f}" if tp + fp else "—"
    recall = f"{tp / (tp + fn):.3f}" if tp + fn else "—"
    return (
        f"| {dataset} | {name} | {elements} | {pairs:,} | {tp} | {fp} | {fn} | {tn:,} | "
        f"{precision} | {recall} | {seconds:.4f} |"
    )


def _corpus_rows() -> tuple[list[str], list[str]]:
    structure, mep, mep_mm = build_corpus()
    elements = sum(len(model.by_type("IfcElement")) for model in (structure, mep, mep_mm))
    labels = load_labels()
    expected = {case for case, label in labels.items() if label.clash}
    rows = []
    notes = []
    for name, engine in ENGINES.items():
        metre_hits, metre_s = _measure(engine, structure, mep)
        mm_hits, mm_s = _measure(engine, structure, mep_mm)
        hits = {"m": metre_hits, "mm": mm_hits}
        actual = {case for case, label in labels.items() if label.pair in hits[label.unit]}
        rows.append(
            _row(
                "Labelled corpus",
                name,
                elements,
                len(labels),
                expected=expected,
                actual=actual,
                seconds=metre_s + mm_s,
            )
        )
        false_positives = sorted(actual - expected)
        if false_positives:
            cases = ", ".join(f"`{case}`" for case in false_positives)
            notes.append(f"{name} false positives are {cases}.")
    return rows, notes


def _grid_rows(cells: int) -> list[str]:
    grid = build_grid(cells)
    elements = len(grid.by_type("IfcElement"))
    expected = set()
    for index in range(cells):
        first, second = sorted((stable_guid(f"clash-grid-{index}-a"), stable_guid(f"clash-grid-{index}-b")))
        expected.add((first, second))
    rows = []
    for name, engine in ENGINES.items():
        actual, seconds = _measure(engine, grid, grid)
        rows.append(
            _row("Grid", name, elements, comb(elements, 2), expected=expected, actual=actual, seconds=seconds)
        )
    return rows


def main() -> None:
    rows, notes = _corpus_rows()
    for cells in GRID_CELLS:
        rows.extend(_grid_rows(cells))
    report = "\n".join(
        [
            "# P18 clash kernel benchmark",
            "",
            f"Python {platform.python_version()}, IfcOpenShell {ifcopenshell.version}, "
            f"{platform.system()} {platform.machine()}.",
            f"Hard clash tolerance is {TOLERANCE_M:.3f} m. "
            "Wall time includes tessellation and clash detection.",
            "",
            "| Dataset | Engine | Elements | Scored pairs | TP | FP | FN | TN | "
            "Precision | Recall | Wall s |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            *rows,
            "",
            "The corpus times both structure–MEP comparisons and scores the eight hand-labelled pairs. "
            "The millimetre run uses the full MEP copy and contributes the `crossmodel_mm` label. "
            "The grid scores every unordered pair, with one known overlap per cell.",
            "",
            *notes,
            "",
            "The tree uses IfcOpenShell's reported protrusion or piercing distance and first witness point. "
            "Piercing depth depends on the tessellated edges. The native tree can miss coincident solids.",
            "",
            "Reproduce with `uv run python -m benchmarks.clash` from the repository root.",
            "",
        ]
    )
    RESULTS.write_text(report, encoding="utf-8")
    sys.stdout.write(report)


if __name__ == "__main__":
    main()
