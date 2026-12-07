# Federation clash scale benchmark

The production job checks every unordered model pair for hard clashes at 0.01 m tolerance. The federation alternates beam and duct models with rectangular extrusions and one planted overlap per model pair. File sizes and RSS use MiB.

The job limits are 8,192 MiB and 900 s. Job time includes worker startup and shutdown. Mesh + clash includes service and persistence time after subtracting IFC opens. Generation includes seeding the temporary database. A dash indicates an unavailable measurement.

| Target MiB | Total MiB | Models | Elements | Model pairs | Hits | Planted | Generate s | Open s | Mesh + clash s | Job s | Peak RSS MiB | RSS cap | Timeout | Outcome |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| 5 | 5.001 | 4 | 8514 | 6 | 6 | 6 | 0.206 | 0.092 | 5.934 | 6.809 | 267.234 | PASS | PASS | PASS |
| 50 | 50.002 | 4 | 81520 | 6 | 6 | 6 | 0.869 | 1.378 | 60.151 | 62.765 | 1182.109 | PASS | PASS | PASS |
| 200 | 200.001 | 4 | 320537 | 6 | 6 | 6 | 2.870 | 2.673 | 175.643 | 178.949 | 3192.766 | PASS | PASS | PASS |

Environment (5 MiB) — Python 3.12.13, IfcOpenShell 0.9.0.post1, Darwin 25.6.0 arm64, address-space limit unavailable.

Environment (50 MiB) — Python 3.12.13, IfcOpenShell 0.9.0.post1, Darwin 25.6.0 arm64, address-space limit unavailable.

Environment (200 MiB) — Python 3.12.13, IfcOpenShell 0.9.0.post1, Darwin 25.6.0 arm64, address-space limit unavailable.

Projection (not measured; 16 GiB dev machine): from 50 MiB to 200 MiB, peak RSS grows about 13 MiB per IFC MiB and mesh + clash time about 0.8 s per IFC MiB. On that basis, 500 MiB projects to about 7–8 GiB and 400–450 s, right at the 8,192 MiB cap. 1,000 MiB projects to about 13–16 GiB and 800–900 s, so it would fail the cap. One process holds every model's mesh cache, so memory and not time is the limit. The fix is to evict a model's meshes once it has no pairs left, or to run pairs in separate workers. Measure 500 MiB and 1 GiB on a host with 32 GiB or more.

Reproduce with `uv run python -m benchmarks.clash_scale --target-mb 5` from the repo root. Set `--target-mb` and `--models` to the values in the row.
