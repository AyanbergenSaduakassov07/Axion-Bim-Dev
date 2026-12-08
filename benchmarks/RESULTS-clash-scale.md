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

### Where the remaining memory goes (W30, 2026-12-07)

Measured on one 12 MiB model of the 50 MiB federation (19,683 box elements, 24 vertices and 36 faces each):

| Holder | Size | Lifetime |
|---|---|---|
| Open `ifcopenshell.file` | 61–85 MiB (≈5.4 MiB per IFC MiB) | whole job; clash hits resolve to its entities |
| Cached `triangulation_element` list | ≈64 MiB (≈3.3 KiB per element) | whole job (mesh cache) |
| Geometry kernel during tessellation | ≈67 MiB | freed when the model's tessellation ends |
| Triangle BVH, per side | 35–55 MiB | freed after each pair (W29) |

`no-normals` saves 2 MiB of the 148 MiB tessellation cost, so it is not worth a setting. The tree only accepts native `triangulation_element` objects, so the cache cannot be swapped for compact NumPy arrays without a custom BVH. Evicting a model's meshes after its last pair does not lower the peak, because the pair that finishes the first model still needs every model meshed. No source change was made. The next real reduction is a custom array-based BVH, or running pairs in separate processes that each open only two models. Both are larger jobs than this wave.

## G-32 isolated pair workers (W35, 2026-12-08)

Federations above `ISOLATE_ABOVE_MB` (700 MiB on disk) clash each model pair in its own worker process (`axiom.services.clash_worker`). A worker opens only its two models, so the job's peak memory follows the largest pair, not the whole federation. Each model is meshed again for every pair it is in. `AXIOM_CLASH_ISOLATE_MB=0` forces isolation and `AXIOM_CLASH_WORKERS` runs that many pairs at once. A job timeout kills the job's whole process group, workers included. The peak-RSS column adds the job process's high-water mark to the largest worker's.

| Target MiB | Mode | Workers | Mesh + clash s | Job s | Peak RSS MiB (job + largest worker) | Hits |
|---:|---|---:|---:|---:|---:|---:|
| 50 | in-process | — | 75.391 | 77.124 | 789.781 | 6/6 |
| 50 | isolated | 1 | 77.345 | 77.745 | 719.266 (118.5 + 600.8) | 6/6 |
| 200 | in-process | — | 298.107 | 302.634 | 1838.594 | 6/6 |
| 200 | isolated | 1 | 364.119 | 364.527 | 2118.859 | 6/6 |
| 200 | isolated | 3 | 205.740 | 206.193 | 1835.469, concurrent workers not summed | 6/6 |

Findings:

- At this four-model shape one pair holds half the federation. That is why isolation saves little memory here: −9% at 50 MiB, and at 200 MiB the worker peak equals the in-process peak. Most of the peak comes from tessellating and building the BVHs for the pair being checked, which both paths hold. Isolation drops the other models' open files and cached meshes. That saving grows with the model count.
- With one worker, the time cost was +22% at 200 MiB (364 s against 298 s; both runs on the same loaded host). Three workers brought the run to 206 s, but each concurrent worker needs its own memory.
- 500 MiB and 1 GiB remain unmeasured. The in-process projection of about 9 MiB RSS per IFC MiB is why the threshold is 700 MiB: below it the in-process path stays under 8 GiB and avoids the re-meshing cost that previously timed out the 214 MB hospital.
