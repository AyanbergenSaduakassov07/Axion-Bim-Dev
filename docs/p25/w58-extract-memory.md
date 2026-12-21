# W58: lower `extract` peak memory

File: `demo/real/pilot-models/sixty5/arc.ifc` (327 MB, 16,401 elements). Peak RSS from `resource.getrusage` (macOS, MB); opening the file alone peaks at 1,748 to 1,895 MB.

## Where the memory goes

Bisecting `extract` stage by stage on arc: properties +190 MB, quantities +650 MB, everything else (containers, aggregates, materials, classifications, origins) under 10 MB. `tracemalloc` on kitchen.ifc: 98 MB retained in Python, almost all of it pydantic `BaseModel` instances (`main.py:280`, 448k objects at 179 B each); strings are about 10 MB. It is not geometry, not cached IFC wrappers, not pset dicts: it is the snapshot itself. arc has 1,510,132 `PropertyValue` and 1,288,678 `Quantity` rows, but only 58,466 and 68,513 distinct ones (kitchen: 89,871 to 6,345, and 30,990 to 1,279).

## Change

`extractor.py`: `extract` keeps a per-call pool; `_properties` and `_quantities` return the first equal frozen row instead of a new one (`_share`). Rows are frozen, so sharing is safe. The key includes `type()` and `repr()` of values so 1, True and 1.0 are not merged. The pool dies with the call.

## Numbers (arc.ifc, extract only)

| Run | Peak RSS | Time |
|---|---|---|
| before, 3 runs | 2,531 / 2,517 / 2,193 MB | 32 / 42 / 93 s |
| after, 3 runs | 1,913 / 1,360 / (run 1 of pair) MB | 66 / 79 s |

The machine was under memory pressure and other load during these runs (RSS and wall times swing by hundreds of MB and tens of seconds between identical runs), so read the gain as roughly 600 MB (about 25 to 75 % of the extract increment of about 780 MB), and the time as not measurably different from noise (hashing the rows costs a few seconds; cleaner timing not obtained). Not measured here: the 4.6 GB full-audit peak, whose other components (schema check, norms) are untouched.

## Output equality

SHA-256 of `snapshot.model_dump_json()` before and after, identical on three files: str.ifc 2e984e3473ffe1ec, kitchen.ifc 8cc34a9d83a06370, arc.ifc 0876ee79475ca4d4.

Test: `tests/test_extract.py::test_shared_rows_keep_exact_values` (all fixtures). Ran `test_extract*.py`, `test_audit_evidence`, `test_beam_span`, `test_evidence_pipeline`, `test_identity_match`, `test_ingest`: 111 passed. Full suite not run.

## Left

Remaining extract cost is the 127k distinct rows plus per-element pydantic objects (about 16k elements, plus the tuples). Going further needs a slimmer Snapshot model (slots or dataclasses), which changes the model contract; not done.
