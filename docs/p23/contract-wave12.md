# P23 wave 12 — СП РК 1.02-117 Annex Б checks + revision identity (frozen 2026-12-04)

Base: main 796b2e3. Lead: Claude (merges, pushes). Codex never commits to main, merges or pushes; it may not
bind e2e ports (8766/5174, 8767/5175). Codex commits on its own task branch only.

## T50 (Codex) — clash mode `openings`: objects in front of doors and windows (Annex Б.1 item 13)
Worktree `../axiom-bim-dev-p23-t50`, branch `agent/p23-codex-t50`.
Owned: new `src/axiom/clash/openings.py`, `src/axiom/services/clash.py` (mode wiring only), `src/axiom/api/clash.py`
(mode literal only), new migration `src/axiom/repo/migrations/versions/0031_clash_openings.py`, new
`tests/test_clash_openings.py`.
- For every IfcDoor and IfcWindow in the first model of each pair, build an approach box on each face of the
  filling: door depth 1.0 m, window depth 0.3 m, the filling's width and height (from its Body bounding box in
  world coordinates, oriented by its placement). Elements of the second model (same model allowed, as today's
  intra-model pairs) whose Body intersects a box are hits. Ignore the filling itself, its host wall, IfcOpeningElement,
  IfcSpace, and other fillings of the same opening.
- Store hits like zones results: `kind` = "hard" always, `reason` = "blocks door approach" / "blocks window".
  Depths are module constants with a `shortcut:` comment (fixed depths, upgrade to per-stage/ИТЗ values).
- `mode="openings"` needs explicit `model_pairs` (same 422 rule as zones). Engine label `openings-v1`.
- Migration 0031 extends `ck_clash_runs_mode` with 'openings' (follow 0030's inline-check pattern); downgrade
  deletes openings runs first, as 0030 does for zones.
- Known-answer tests on generated IFC (ifcopenshell.api, same style as existing clash tests): a column 0.5 m in
  front of a door → 1 hit; the same column 1.5 m away → 0; a column in front of a window within 0.3 m → 1;
  host wall not reported; migration up/down round-trip.
Gate: `uv run pytest tests/test_clash_openings.py tests/ -k "clash or migration" -q`, ruff check + format.

## T51 (Codex) — room programme check (Annex Б.1 item 15)
Worktree `../axiom-bim-dev-p23-t51`, branch `agent/p23-codex-t51`.
Owned: new `src/axiom/rooms.py`, `src/axiom/cli.py` (one new command only), new `tests/test_rooms.py`.
- Input: a CSV room programme with header `match,count_min,count_max,area_min_m2,area_max_m2`; `match` is an
  fnmatch glob on IfcSpace Name or LongName (case-sensitive, like clash zone_names); empty bounds = unbounded.
- Per row: matched space count and total area. Area per space: Qto_SpaceBaseQuantities NetFloorArea, else
  GrossFloorArea, else the space is counted but its area is unknown → the row's area verdict is `not_evaluated`
  (never 0). Units: convert with the model's area unit (ifcopenshell.util.unit) to m².
- Row result: `pass` / `fail` / `not_evaluated`, with count, area_m2 (or null), the bounds, and the matched
  GlobalIds. Validate the CSV at the boundary: unknown header, non-numeric bound, min > max → clear error, exit 2.
- CLI: `axiom rooms MODEL.ifc --programme rooms.csv [--json]`; exit 0 all pass, 1 any fail, 2 bad input.
  Table output by default (rich, like other commands). Pure function `check_programme(model, rows)` for reuse.
- Known-answer tests on a generated IFC with 3 spaces (two "Office*" with quantities, one "WC" without):
  count pass/fail, area pass/fail, missing quantity → not_evaluated, mm-unit model converts, bad CSV → exit 2.
Gate: `uv run pytest tests/test_rooms.py tests/ -k "cli or rooms" -q`, ruff check + format.

## T52 (Claude) — revision diff identity across audits
Demo DB: Revit office r1→r2 compare shows +0.0 with 1654 new / 1654 resolved, both MHI 91.2. Find whether
finding identity breaks across config/rule versions or re-audits, fix the root cause with a regression test.
Owned: revision compare service/repo and its tests (paths named in the fix commit).

## Later (not this wave)
T53 openings mode in ClashPanel + 3D (after T50). Rooms in the app (after T51 proves the format).

## Rules
No IFCs, secrets or provider calls in git or tests. Blocking checks unchanged.

## Wave 12b (after T50/T51 merged, base f4ec891)

### T53 (Codex) — openings mode in the Clash page
Owned: apps/web/src/pages/Clash.tsx, i18n-ru.ts / i18n-kk.ts (new keys only), apps/web/e2e/clash.spec.ts (one case).
- Mode select gains `openings` ("Doors and windows"). Two selects reuse `ZoneModelSelect`: "Doors and windows from"
  (filling model) and "Elements from"; send `{mode: "openings", model_pairs: [[filling, element]]}`.
- Hide the pair picker / scope / tolerance controls for openings exactly as for zones.
- Run list and run header label openings runs ("Door and window approach").
- Results already carry `reason` ("blocks door approach" / "blocks window"); show it where zone reasons show.
- Every new string in ru and kk (i18n.test.ts enforces parity).
- Gate: `cd apps/web && npx tsc -b && npm test && npm run lint` (no e2e run: ports belong to the lead).

### T54 (Codex) — room programme in the app
Owned: new src/axiom/api/rooms.py (router, registered in app.py with one line), new tests/test_api_rooms.py,
new apps/web/src/pages/Rooms.tsx, one Route in main.tsx, one Link in Overview.tsx next to "Quantities",
i18n-ru.ts / i18n-kk.ts (new keys only), regenerated openapi.json + schema.d.ts.
- `POST /api/v1/revisions/{revision_id}/rooms` body `{"programme_csv": str}` (max 256 KB) → list of RoomResult
  (asdict of axiom.rooms.RoomResult). Reuse `read_programme` by parsing from text (add a `parse_programme(text)` in
  rooms.py and make `read_programme` call it). Bad CSV → 422 with the ValueError message. Permission
  `require("read", ("revision", "revision_id"))`, file via `browse.revision_file` like api/cobie.py.
- Rooms page: textarea (prefilled with the header line), Check button, results table (match, count vs bounds,
  area vs bounds, status chip, GlobalId count), error text on 422. No persistence.
- Gate: `uv run pytest tests/test_api_rooms.py tests/test_rooms.py -q`, ruff, `uv run python scripts/export_openapi.py
  && git diff --exit-code apps/web/src/api/openapi.json` after regenerating, and the web gate above.
