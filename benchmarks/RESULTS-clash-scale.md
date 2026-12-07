# Federation clash scale benchmark

The production job checks every unordered model pair for hard clashes at 0.01 m tolerance. The federation alternates beam and duct models with rectangular extrusions and one planted overlap per model pair. File sizes and RSS use MiB.

The job limits are 8,192 MiB and 900 s. Job time includes worker startup and shutdown. Mesh + clash includes service and persistence time after subtracting IFC opens. Generation includes seeding the temporary database. A dash indicates an unavailable measurement.

| Target MiB | Total MiB | Models | Elements | Model pairs | Hits | Planted | Generate s | Open s | Mesh + clash s | Job s | Peak RSS MiB | RSS cap | Timeout | Outcome |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| 5 | 5.001 | 4 | 8514 | 6 | 6 | 6 | 0.257 | 0.112 | 8.208 | 9.242 | 219.562 | PASS | PASS | PASS |
| 50 | 50.002 | 4 | 81520 | 6 | 6 | 6 | 0.915 | 0.899 | 75.391 | 77.124 | 789.781 | PASS | PASS | PASS |
| 200 | 200.001 | 4 | 320537 | 6 | 6 | 6 | 3.034 | 3.662 | 298.107 | 302.634 | 1838.594 | PASS | PASS | PASS |

Environment (5 MiB) — Python 3.12.13, IfcOpenShell 0.9.0.post1, Darwin 25.6.0 arm64, address-space limit unavailable.

Environment (50 MiB) — Python 3.12.13, IfcOpenShell 0.9.0.post1, Darwin 25.6.0 arm64, address-space limit unavailable.

Environment (200 MiB) — Python 3.12.13, IfcOpenShell 0.9.0.post1, Darwin 25.6.0 arm64, address-space limit unavailable.

Reproduce with `uv run python -m benchmarks.clash_scale --target-mb 5` from the repo root. Set `--target-mb` and `--models` to the values in the row.

## G-32 memory breakdown at 50 MiB

Run `uv run python -m benchmarks.clash_scale --target-mb 50 --profile-memory` to log memory around IFC opens, mesh-cache lookups, BVH construction, clash queries and pair completion. The profile reports current RSS, the worker's RSS high-water mark, live allocations visible to `tracemalloc`, and Mach physical footprint on macOS. The footprint accounts for compressed pages, which moved in and out of RSS during the runs. Phase deltas include the effects of allocator reuse and geometry-kernel work. The unprofiled runs supply the timing and RSS rows above.

IfcOpenShell 0.9.0.post1's Python tree constructor clears ownership of the shared SWIG pointer. Each hard-clash or clearance call now restores ownership so its C++ BVH is freed when the Python tree goes out of scope.

The previous unprofiled peaks were 267.234 MiB at 5 MiB and 1,182.109 MiB at 50 MiB, with job times of 6.809 s and 62.765 s respectively. Both reruns returned all six planted clashes. At 200 MiB the peak fell from 3,192.766 MiB to 1,838.594 MiB, a 42% drop. That rerun shared the CPU with a full test suite, so its 298 s job time is not comparable to the earlier 176 s. Projection (not measured): about 9 MiB of RSS per IFC MiB puts 500 MiB near 4.5 GiB, inside the cap, and 1 GiB near 9 GiB, still just over the 8 GiB cap. 500 MiB and 1 GiB remain unmeasured. The address-space limit was unavailable on the test host, so the RSS-cap column compares the observation to 8,192 MiB.
