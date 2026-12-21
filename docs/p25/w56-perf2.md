# W56 perf2: schema-check worker and passport/TEP review on arc.ifc

File: `demo/real/pilot-models/sixty5/arc.ifc` (327 MB, IFC2X3, 16.5k products). One run at a time under `/usr/bin/time -l`, 10 cores, 2026-12-16. Baseline code is `main` (25301cb). Scripts were in the session scratchpad (`p2/phases.py`, `p2/review.py`).

## Results

| Step | Before | After | Findings |
|---|---|---|---|
| `measure_tep` (inside passport/TEP review) | 72 s (cProfile run), process 87 s total | 29.6 s, process 32 s total | identical (hash 8e7cdf99c09f over passport, TEP items, 136 review findings) |
| passport/TEP review, peak RSS | 1.95 GB | 2.85 GB (+0.9 GB) | |
| `read_passport`, `run_passport_review` | 0.0 s | 0.0 s | |
| schema-check worker | 140.8 s, 2.13 GB | not changed | 68,655 assertions, hash f229abe61957 |

Small files, TEP+passport output hash equal before and after: facade 4dbe2a2128ba (2.7 s to 1.2 s), str 06635788bec3 (4.8 s to 2.4 s), kitchen d9b6ede6573b (91 s to 46 s, RSS 0.43 to 1.81 GB). Regression test: `tests/test_tep.py::test_parallel_tessellation_matches_per_element_shapes` (three fixtures, equal `measure_tep` output with and without the iterator).

## Passport/TEP: why 69 s, and the fix

Passport is free. All the time is `ifcopenshell.geom.create_shape`, called once per element, serially, from `_building_tops` (`tep.py`): 16,511 calls, 70.5 of 71.7 profiled seconds, in C++. Shapely, numpy and the rest of the TEP code total about 1 s.

Fix: `_building_tops` first collects the in-scope elements, tessellates them with `ifcopenshell.geom.iterator` on all cores (`_tessellate`, same pattern as `geometry_volumes`), then runs the same per-element loop in the same order with the precomputed shape. Settings are the same two objects as before (slab: world coords; others: world coords and no opening subtraction), so the geometry is the same. An element the iterator cannot produce falls back to `plan_shape`, which keeps the per-element warning and `None` result. Processing order is unchanged, so union and `fsum` inputs are unchanged.

Cost: peak RSS grows because all shapes are held at once and the iterator threads allocate (+0.9 GB on arc, +1.4 GB on kitchen). Wall time falls 2.4x on arc; speedup is bounded by the serial parts of the iterator (30 s left, not investigated further).

## Schema-check worker: why 129 to 141 s, not changed

The worker is `ifcopenshell.validate.validate(path, express_rules=True)`; our code around it is negligible (`_report_on_owners` 0.0 s, assertion conversion small). Split measured on arc:

| Phase | Seconds |
|---|---|
| open + header + per-entity schema loop (`validate.py`: attribute type checks, inverses, GlobalId uniqueness, in Python for every instance) | about 63 |
| EXPRESS rules (`rule_executor.run`: pytest-rewritten asserts from `rules/IFC2X3.py`, run per entity and per attribute value) | 77.6 |

cProfile shows the cost is spread over vendor Python: about 265M `isinstance` calls, 8.8M `file.__getitem__`, 7.8M `str.split` (from the rules' `is_entity`), 6.5M `import_module` (derived-attribute lookups), pytest `_saferepr` on the 68,655 failing asserts. No single hotspot in our code, no O(n^2), no repeated `by_type`.

Tried: memoising the rules' `is_entity` by class name (patched in through `rule_executor.ast`). Output identical on kitchen (hash 950c3e69d679) but no measurable gain (13.1 s vs 12.7 s rule phase), so not kept.

Not implemented, needs a decision:
1. Run the schema loop and the EXPRESS rules in two concurrent workers. Both phases only read the file and the rules run last in `validate()`, so concatenating logger statements in that order gives the same list. Wall time would drop to about 78 s, at the price of two 2+ GB processes at once and a change to the worker memory/timeout contract (`job_mem_mb`).
2. Shard the per-entity loops across processes by step-id range. Needs a fork of the vendor loop and a global GlobalId-uniqueness merge; larger change.
3. Vendor-side fixes (upstream IfcOpenShell): cache `is_entity`/`schema_by_name`, avoid pytest repr for passing asserts.

## Review follow-up (streaming, thread cap)

Changes after review: thread count comes from `quantities.geometry.worker_threads()` (affinity-aware, at most 8; also used by `geometry_volumes`); `_tessellate` is a generator over chunks of 2000 elements, each shape is measured by the pure `_measure` as it arrives and dropped, and `_apply` adds the results to the storeys in the original element order (fallback `plan_shape` for ids the iterator skipped; a warning is logged when a chunk yields nothing).

| File | measure_tep | Process peak RSS | Output hash |
|---|---|---|---|
| arc.ifc, before (main) | 72 to 83 s | 1.95 GB | 8e7cdf99c09f |
| arc.ifc, first version (all shapes held) | 29.6 s | 2.85 GB | 8e7cdf99c09f |
| arc.ifc, streaming | 42 s | 1.99 GB | 8e7cdf99c09f |
| kitchen.ifc, before | 91 s | 0.43 GB | d9b6ede6573b |
| kitchen.ifc, streaming | 41 to 54 s | 1.36 GB | d9b6ede6573b |
| facade, str | 1.9 s, 3.0 s | 0.22, 0.75 GB | 4dbe2a2128ba, 06635788bec3 (unchanged) |

Streaming trades time (29.6 to 42 s on arc, now about 2x faster than before instead of 2.4x) for memory: arc RSS is back to the baseline. Chunk size 2000 vs 6000 made no difference to time; kitchen keeps about +0.9 GB, which looks like iterator thread allocation rather than held shapes.
