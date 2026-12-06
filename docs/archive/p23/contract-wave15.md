# P23 wave 15 — credibility gaps G-30, G-44, G-06 (frozen 2026-12-06)

Base: bfd010f (wave 14 tip, fast-forwarded into main). Lead: Claude (merges, pushes). Codex never commits to main,
merges or pushes; it may not bind e2e ports (8766/5174, 8767/5175). Codex commits on its own task branch only.
Gap IDs: [credibility plan](../standards/credibility-plan.md).

## T55 (Codex) — clash matrix: tolerance and clearance per model pair (G-30)
Worktree `../axiom-bim-dev-p23-t55`, branch `agent/p23-codex-t55`.
Owned: `src/axiom/services/clash.py`, `src/axiom/api/clash.py`, `src/axiom/repo/clash.py` (or wherever
`insert_run` lives), `src/axiom/repo/tables.py` (one column), new migration
`src/axiom/repo/migrations/versions/0032_clash_pair_settings.py`, new `tests/test_clash_matrix.py`.
- New optional run input `pair_settings: [{a_model_id, b_model_id, tolerance_m, clearance_m?, responsible?}]`.
  Modes `hard` and `clearance` only (422 for zones/openings). For a listed pair (unordered match) the hard/insulated
  check uses that pair's `tolerance_m`; in clearance mode it uses the pair's `clearance_m` (fallback: run value).
  Unlisted pairs keep the run-wide values. Validate each value with the existing `check_tolerance` /
  `check_clearance`; unknown model id or duplicate pair → 422; `responsible` free text ≤ 80 chars.
- Store on the run as JSON column `clash_runs.pair_settings` (nullable; migration 0032 with a working downgrade).
  Expose it in the run read schema. Each stored result keeps the threshold it was judged at: add it to the result
  dict only if the results table already has a free JSON field; otherwise skip (run-level settings are enough).
- Known-answer tests on generated IFC (style of existing clash tests): two models, overlap depth 20 mm;
  run tolerance 0.01 → hit; pair tolerance 0.05 → no hit for that pair while another pair still hits;
  clearance pair override; validation errors (bad pair, zones mode, out-of-range value); migration up/down.
Gate: `uv run pytest tests/test_clash_matrix.py tests/ -k "clash or migration" -q`, ruff check + format.

## T56 (Codex) — demo and store integrity (G-44)
Worktree `../axiom-bim-dev-p23-t56`, branch `agent/p23-codex-t56`.
Owned: `scripts/real_models_demo.py`, new `demo/real/manifest.sha256.json` generator logic inside that script,
`src/axiom/cli.py` (one new command), new `src/axiom/services/store_check.py`, `src/axiom/api/app.py` (lifespan
call + health field only), new `tests/test_store_check.py`.
- Seed: `--write-manifest` records `{relative path: sha256}` for every model it uploads into
  `demo/real/manifest.sha256.json`; on a normal seed run, a file whose hash differs from the manifest fails its own
  step (same pattern as `_check_unique`, never ends the whole seed). No manifest → seed behaves as today.
- Store check: `check_store(engine, files_dir, full=False)` returns `{checked, missing: [...], corrupt: [...]}` for
  every revision's stored file (`files_dir/{sha}.ifc`). `full=False` checks existence only (cheap, run at API startup,
  logged as a warning when anything is missing, count exposed on the existing health endpoint as `store_missing`);
  `full=True` rehashes (CLI `axiom store-check [--full] [--json]`, exit 1 when anything is missing/corrupt).
- Tests: temp store with one good, one missing, one tampered file; startup does not fail on missing files;
  CLI exit codes; seed manifest mismatch fails its step only (unit-test the helper, no network).
Gate: `uv run pytest tests/test_store_check.py tests/ -k "cli or health or seed" -q`, ruff check + format.

## T57 (Claude) — requirement-set id beside every score (G-06)
Lead checkout. Score responses, Quality page and report show the requirement set (config version and standard
pack ids/versions) beside the MHI; the revision compare refuses to show a score delta across different sets.
