# Large IFC processing benchmark

EX-11 measures IFC processing at 50, 200 and 500 MiB under the upload worker's address-space cap.
Run on Linux from the repository root to exercise `RLIMIT_AS`. The production runner attempts the same
limit on macOS, where it may be unavailable. The result records whether the upload worker could set it.

```sh
for size in 50 200 500; do
  AXIOM_JOB_MEM_MB=8192 uv run python scripts/bench_large.py \
    --target-mb "$size" --seed 0 --output "/tmp/axiom-large-${size}.json"
done
```

The script writes the largest whole number of storeys that fits each budget. Every storey repeats a 12 m by 8 m
layout with walls, a slab, columns, beams and a door with an opening. Products have solid geometry, property sets
and base quantities. The seed determines the IFC GlobalIds. The generated IFC, SQLite database and worker
measurements are temporary files. JSON records the IFC hash, actual size, tool versions, settings and step results.
Each invocation appends one row below. To append to a separate table, copy this file and pass `--markdown`.

Ingest and audit share a production runner child. Schema and EXPRESS validation use the audit service's own
validator and timeout (120 s, with its production 8192 MiB cap). Audit runs the built-in rules and MHI and includes
the schema result. The audit wall time excludes the separately timed schema call. Quantities use the default
class-grouped service with declared quantities, measured in a separate capped runner child. Times exclude model
generation. RSS values are process high-water marks in decimal MB. Ingest and audit RSS include earlier work
in their worker. Schema RSS is from the validator subprocess and quantities RSS is from its own worker.
`RLIMIT_AS` caps virtual address space per process. `AXIOM_JOB_TIMEOUT_S` controls the outer job timeout
(900 s by default).

A timeout or crash can leave RSS unavailable. The row and JSON retain the measurements and error that were
available, and the command exits with status 1 when a step could not complete. The lead runs the three large cases
and records any size that hits a limit. Automated tests exercise the CLI at 1 MiB.

| Target (MiB) | IFC bytes | Seed | Storeys | Platform | Runner cap | Ingest | Schema | Audit | Quantities | Result |
| ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- |
| 50 | 52419146 | 0 | 2694 | Darwin arm64 | 8192 MiB (unavailable) | 8.813 s / 811.7 MB (completed) | 37.170 s / 851.2 MB (completed) | 2.749 s / 862.5 MB (completed) | 2.059 s / 485.6 MB (completed) | completed |
| 200 | 209715045 | 0 | 10474 | Darwin arm64 | 8192 MiB (unavailable) | 40.739 s / 2183.3 MB (completed) | 120.261 s / — (error) | 13.467 s / 2183.3 MB (completed) | 7.262 s / 1541.2 MB (completed) | error: exceeded the time limit of 120 s |
| 500 | 524274279 | 0 | 26017 | Darwin arm64 | 8192 MiB (unavailable) | 93.901 s / 4511.0 MB (completed) | 122.239 s / — (error) | 27.533 s / 4558.9 MB (completed) | 16.912 s / 3695.2 MB (completed) | error: exceeded the time limit of 120 s |
| 200 | 209715045 | 0 | 10474 | Darwin arm64 | 8192 MiB (unavailable) | 41.655 s / 1955.3 MB (completed) | 184.212 s / 1586.6 MB (completed) | 15.378 s / 1955.3 MB (completed) | 9.765 s / 1376.1 MB (completed) | completed (T20, ~300 s schema timeout) |

## Findings (2026-12-01, lead run on macOS arm64)

- Ingest, audit and quantities complete at 500 MiB: ingest 94 s at 4.5 GB peak RSS, under the 8 GiB cap. macOS does not enforce `RLIMIT_AS`, so the cap itself is unproven here; repeat on Linux before relying on it.
- Schema and EXPRESS validation exceed their 120 s timeout at 200 MiB and above (37 s at 50 MiB, so roughly linear). Above about 150 MiB the audit therefore records `IFC-SCHEMA` as not evaluated and the audit is incomplete.
- Options for the owner: raise the validator timeout with size, run schema validation as its own background job, or state the limit at upload.
