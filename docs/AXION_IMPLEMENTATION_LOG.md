# AXION implementation log — 2026-11-16

## Baseline checks (before any change)
| Project | Command | Result |
|---|---|---|
| axiom-bim | `uv run pytest -q` | 271 passed, 1 xfailed (one earlier `-x` run failed `test_migrations.py` once, concurrent with another process; passed alone and in 2 later full runs; unexplained) |
| axiom-bim | `uv run ruff check src tests` | clean |
| Structra | `uv run pytest -q` | 569 passed |
Not run: web typecheck/vitest/Playwright for either project, Structra ruff before change, Axion shell tests.

## Change 1 — Structra slab export (defect found by the bridge)
Reproduction: `structra synth --seed 4` → `structra run … --formats ifc` → `axiom audit model.ifc`: MAT-001 fail ×3 (high), QTO-001 fail ×3 (medium), all `IfcSlab`.
- `Structra/tests/integration/test_slab_export.py` (new): RED first (2 failed), then GREEN.
- `Structra/engine/structra/bim/ifc.py`: slab loop writes `Qto_SlabBaseQuantities` (Depth mm, GrossArea m², GrossVolume m³) and registers slab in `products`.
- `Structra/engine/structra/bim/ifc_semantics.py`: `_slab_materials()` adds one `IfcMaterialLayerSet` per slab thickness, material named "…unconfirmed (to be set from the finish schedule or by the engineer)".
Verification: Structra suite 570 passed + new tests (19 integration pass); `ruff check engine tests` clean; Axiom re-audit: MAT-001 3/3 pass, QTO-001 27/27 pass, no new failures.
No tolerance, geometry or engineering calculation changed.

## Change 2 — docs (axiom-bim/docs)
Added `AXION_PROJECT_AUDIT.md`, `AXION_ARCHITECTURE.md`, `AXION_ROADMAP.md`, `AXION_ENGINEERING_DECISIONS.md`, this log; appended D-51 to `DECISIONS.md`. Existing AUDIT.md/PLAN.md left as-is (they cover Axiom-only scope).

## Not done, on purpose
- No commits (Structra change is uncommitted on `main`; axiom-bim docs uncommitted on `feat/ru-copilot-chat`).
- No dependency pin changes (ifcopenshell split needs owner approval).
- No edit-operation kernel or agent write tools: architecture documented, not built; no evidence yet that the 3-op contract is right without a real engineer workflow.
- Axion shell, Structra roadmap, licence path untouched.

## Outstanding
Unreproduced flaky migration test; ifcopenshell pin split; Structra stale branches; independent drawing sets; licence decision.
