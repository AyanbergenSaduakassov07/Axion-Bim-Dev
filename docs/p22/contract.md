# P22 contract — R1 identity matching and viewer measure

Frozen 2026-11-30 by the lead. Two independent tasks with disjoint files. Closes two rows of the roadmap
limitations table: "GlobalId-only revision matching" and "no ... measure tools".

## T1 — candidate identity matching (Codex, `agent/p22-codex-identity-match`)

### Outcome

When an authoring tool re-exports elements with new GlobalIds, the comparison lists likely `removed → added` pairs
with a confidence and its reasons. A project editor confirms or rejects each one. A re-run comparison of the same
revision pair treats confirmed pairs as the same element (modified, not removed + added). Nothing is matched without
a human decision.

### Lead decisions

| # | Decision |
|---|---|
| M1 | New pure module `src/axiom/revision/match.py`: `suggest(old: Snapshot, new: Snapshot, d: DiffResult) -> tuple[Candidate, ...]`. `Candidate(base_global_id, head_global_id, ifc_class, confidence: float, reasons: tuple[str, ...])`, frozen dataclass. No IFC or DB access. |
| M2 | Only `removed` × `added` elements of the **same `ifc_class`**; uncertain (duplicate) GlobalIds never take part. |
| M3 | Candidate generation by shared keys, never full cross product: equal non-empty `tag`; `origin_m` in the same or a neighbouring 0.05 m grid cell; equal `(name, object_type, storey_global_id)` with non-empty name. |
| M4 | Score in [0, 1], additive weights then clipped: tag equal 0.45; origin distance ≤ 0.01 m 0.35 (≤ 0.05 m 0.2); name equal 0.1; object_type equal 0.05; storey/container equal 0.05; equal material name set 0.05; property value overlap (Jaccard over `(pset, name, value)`) × 0.1. Reasons are stable codes: `tag`, `origin`, `origin_near`, `name`, `object_type`, `container`, `material`, `properties:<pct>`. Constants named at module top. |
| M5 | One-to-one: greedy by confidence descending, ties broken by `(base_global_id, head_global_id)`. Keep candidates with confidence ≥ `MIN_CONFIDENCE = 0.5`. When the best two candidates of one element differ by < 0.05, drop both (ambiguous) and count them. |
| M6 | `diff(old, new, aliases: Mapping[str, str] | None = None)`: `aliases` maps base GlobalId → head GlobalId; an aliased pair is compared with `_modified` and reported under the head GlobalId with path `identity` (`old`=base id, `new`=head id) plus any other changes. Aliases touching uncertain ids, ids absent from either side, or a different `ifc_class` are ignored. Default `None` keeps current behaviour byte for byte. |
| M7 | Migration `0024_identity_matches`: table `identity_matches(id pk, comparison_id fk comparisons ON DELETE CASCADE, base_global_id, head_global_id, ifc_class, confidence real, reasons_json, status text check in ('suggested','confirmed','rejected') default 'suggested', decided_by fk users null, decided_at null)`, unique `(comparison_id, base_global_id)`. |
| M8 | `services/comparisons.compare` loads confirmed matches from earlier comparisons with the **same base and head revision ids** and passes them as `aliases`; then stores fresh suggestions for still-unmatched removed/added elements and copies the confirmed rows (status kept). Summary gains `identity: {suggested, confirmed, ambiguous}`. |
| M9 | API (`/api/v1`): `GET /comparisons/{id}/matches` → `[{id, base_global_id, head_global_id, ifc_class, confidence, reasons, status}]` ordered by confidence desc, `require("read", ("comparison", ...))`. `POST /comparisons/{id}/matches/{match_id}` `{decision: "confirm"|"reject"|"clear"}` → updated row, `require("write", ("comparison", ...))`; 404 when the match is not in that comparison; audit-logged like other writes. Re-comparing is the existing `POST /comparisons`. |
| M10 | Findings: `revision.classify` is unchanged in this slice (finding events still key on GlobalId). Documented as a known limit. |

### Acceptance

- `tests/test_identity_match.py`: tag-only, origin-only, ambiguous pair dropped, class mismatch never matched, one-to-one under competition, ≤ 50 candidates and < 2 s for 5 000 removed + 5 000 added synthetic elements.
- `tests/test_revision_diff.py`: aliases produce `modified` with `identity` path; invalid aliases ignored; `aliases=None` unchanged.
- Service/API tests: suggestions stored, confirm → re-compare shows the pair as modified, reject persists, 404 cross-comparison, viewer role gets 403 on POST, route-enumeration test (`tests/test_api_auth.py`) still passes.
- `scripts/export_openapi.py` + `npm run gen:api` regenerated; `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` green.

## T2 — viewer measure tool (Claude, `agent/p22-claude-measure`)

Point-to-point distance in the 3D viewer. A "Measure" toggle (`MeasureControls.tsx`, bottom-right of the viewport);
two clicks on geometry place markers and a line; readout in metres (3 decimals; the fragments scene is metric) with
horizontal and vertical components (IFC axis signs are not shown, so ΔX/ΔY/ΔZ was dropped); Esc or the toggle
clears. Picks raycast every loaded model, so it works in the federated view. Files: `apps/web/src/viewer/*`,
ru/kk strings, smoke spec step. Acceptance: unit test for the distance split, Playwright step, web unit + build green.

## T3 — web for T1 (Claude, after T1 merges)

`ComparisonView.tsx`: "Possible re-exported elements" table (classes, confidence, reasons in plain words,
Confirm/Reject for editors), and a "Re-compare with confirmed matches" button calling `POST /comparisons`.
Playwright step in the comparison spec.

## Status

- 2026-11-30: frozen; T1 → Codex, T2 → Claude.
- 2026-11-30: T2 done on `agent/p22-claude-measure` (web unit 45, smoke spec green).
- 2026-11-30: T1 done on `agent/p22-codex-identity-match` (Codex; lead-reviewed, pytest 951 green).
