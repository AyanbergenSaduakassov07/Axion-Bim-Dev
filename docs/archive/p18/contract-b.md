# P18b contract — clearance clashes and auth-on browser test (follow-up slice)

Frozen 2026-11-21 by the lead on private main 2fa549f. Builds on `docs/archive/p18/contract.md` (L1–L10 stay).

## Outcome

1. A coordinator can run a **clearance** check ("anything closer than 50 mm") next to the existing hard
   check, see the measured gap per pair, and export it as BCF.
2. The browser suite proves sign-in, role limits and outsider 404s against a **real auth-on server**,
   not mocked routes.

Non-goals: clash grouping/status tracking, federated viewer (L10 stays), clearance in the AABB engine,
benchmark changes, tolerance presets.

## Lead decisions

| # | Decision | Reason |
|---|---|---|
| L11 | A run has `mode` `hard` (default, unchanged) or `clearance`. Clearance mode reports every cross-model pair whose minimum body distance is **< `clearance_m`** (0 < clearance_m ≤ 0.5 m, required in that mode), including touching and intersecting pairs, which report distance 0. | Matches the common "clearance includes hard" convention; a coordinator sees one complete list. |
| L12 | Clearance uses `ifcopenshell.geom.tree.clash_clearance_many(..., clearance=clearance_m, check_all=True)` on the same world-coordinate meshes as engine A. No new dependency. | Same kernel and license as L8. |
| L13 | The auth-on e2e server is a second API + vite pair started by Playwright on its own ports and data dir, seeded through the `axiom user` CLI. The existing auth-off suite stays as is. | Real 401/403/404 paths without changing the auth-off tests. |

## C1 — clearance clashes, backend (Codex, `agent/p18b-codex-clearance`)

Owned files: `src/axiom/clash/__init__.py`, `src/axiom/services/clash.py`, `src/axiom/api/clash.py`,
`src/axiom/repo/clash.py`, `src/axiom/repo/tables.py` (clash tables, granted during review), `src/axiom/report/bcf.py` (clash part only),
new `src/axiom/repo/migrations/versions/0019_clash_clearance.py`, `src/axiom/jobs/*` only if the job
payload needs it, `tests/test_clash.py`, `tests/test_clash_service.py`, `tests/fixtures/clash_factory.py`,
`tests/fixtures/clash_labels.yaml` (labels live here; `expected/` is the audit-fixture glob), generated `openapi.json` and `apps/web/src/api/schema.d.ts`.

- Kernel: `Clearance(a: str, b: str, distance_m: float, point: tuple[float, float, float])` (frozen,
  `(a, b)` sorted, one entry per pair, smallest distance kept) and
  `clash_clearance(a, b, clearance_m) -> list[Clearance]`; `a is b` behaves like `clash_tree`. Invalid
  clearance (≤ 0 or > 0.5) raises `ValueError`. `clash_tree`/`clash_aabb`/`ENGINES` unchanged.
- Corpus: add labelled cases `near` (30 mm gap) and `far` (100 mm gap). Known answers at
  clearance 0.050 m: deep, shallow, touching, gap, contained, near → reported; far → not. `gap` reports
  distance 0.001 ± 0.0005 m, `near` 0.030 ± 0.0005 m, intersecting/touching 0. At clearance 0.020 m `near`
  is not reported. Label `lshape`/`diagonal` from their real geometry and assert them too. Hard-mode
  answers for existing cases must not change (new cases are hard-mode "not clash").
- Migration 0019: `clash_runs.mode TEXT NOT NULL DEFAULT 'hard'` (check `hard|clearance`),
  `clash_runs.clearance_m REAL NULL`, `clash_results.distance_m REAL NULL`. Existing rows read as hard.
  Clearance results store `depth_m = 0` and `distance_m` = gap; hard results keep `distance_m` NULL.
- Service: `run(engine, project_id, files_dir, tolerance_m=0.010, *, mode="hard", clearance_m=None)`;
  same L6/L9 `not_evaluated` rules; `engine` column `ifcopenshell-tree-clearance` in clearance mode.
- API: `ClashRunIn` gains `mode: Literal["hard","clearance"] = "hard"` and `clearance_m: float | None`
  (422 when clearance mode lacks it or it is out of range; ignored for hard). `ClashRunOut` gains
  `mode`, `clearance_m`; `ClashResultOut` gains `distance_m: float | None`. Same routes, same auth.
- BCF: clearance topics titled `"Clearance: <a_class> × <b_class>"`, description gives the gap in mm;
  GUID = uuid5(namespace, `"clearance:" + a + ":" + b`) so it never collides with a hard topic.
- Tests: kernel known answers above; service run in clearance mode (stored mode, distances, BCF
  re-read with bcf-client: titles and GUID prefix); API 422 cases; an auth test still enumerates every
  route (no new routes expected).
- After API changes: `uv run python scripts/export_openapi.py && (cd apps/web && npm run gen:api)`.

## C2 — auth-on browser test (Claude, `agent/p18b-claude-auth-e2e`)

Owned files: `apps/web/playwright.config.ts`, new `apps/web/e2e/auth-server.spec.ts`, new
`scripts/e2e_auth_seed.py`, `.gitignore` (`.e2e-auth/`). `apps/web/e2e/auth.spec.ts` keeps its mocked cases.

- Seed script: fresh data dir, one project, users `owner`/`viewer`/`outsider` with tokens written to
  `<dir>/tokens.json` (gitignored dir), viewer added with role `viewer`.
- Spec: no token → sign-in screen; owner token → project visible and clash run accepted; viewer token →
  "Run clash check" shows the 403 message; outsider token → the project URL shows not-found (404);
  revoked token → back to sign-in.

## C3 — web clearance controls (Claude, after C1 merges)

`apps/web/src/pages/ClashPanel.tsx`, its test, `apps/web/e2e/clash.spec.ts`, i18n en/ru/kk:
mode select (hard / clearance), clearance input in mm (default 50) shown in clearance mode, results
show "gap mm" for clearance runs and "depth mm" for hard runs.

## Order and review

C1 and C2 run in parallel (disjoint files). Lead reviews C1 read-only, merges C1 then C2 with
`--no-ff`, then implements C3 on main's next branch. Gate: ruff check + format --check, pytest, web
typecheck + unit tests + build, Playwright (all specs, both servers).

## Gate evidence (2026-11-21, lead)

| Item | Evidence |
|---|---|
| C1 | `cc77b4a` (Codex; lead fixes: columns in `repo/tables.py`, distances in `clash_labels.yaml`). `tests/test_clash.py::test_clearance_known_answers` at 20/30/50/500 mm in m and mm models; measured `lshape` 0.490 m, `diagonal` 0.1687 m. Reviewed by lead. |
| C2 | `a82667a` + `bf801ab` (Codex review fixes: AXIOM_DB_URL/AXIOM_AUTH pinned per server and in the seed, token file moved to repo-root `.e2e-auth/` outside the Vite root, mid-session revoke test). Seed run with a decoy inherited `AXIOM_DB_URL` left the decoy untouched. |
| C3 | `8f30fd9` + `d63cd32` (Codex review fixes: clearance requests omit the hidden hard tolerance, fractional-mm clearance input and gap display). `e2e/clash.spec.ts` runs a 50 mm clearance check: 6 rows, gap cells 1.0 and 30.0 mm plus four at 0.0, "Gap, mm" header, run label "Clearance 50 mm", then "Depth, mm" on the older hard run. |
| Integrated main | ruff clean, pytest 623 passed / 1 skipped / 1 xfailed, web typecheck + 30 unit tests + build, Playwright 16/16 (auth-off 11, auth-on 5 against a real `AXIOM_AUTH=on` server). |

Note: the pre-existing auth-off e2e data dir `apps/web/.e2e/` sits inside the Vite root (synthetic data, auth off); move it out if real data ever goes there.

## Open (owner)

- Native ru/kk review of the 7 new clearance strings (last entries of `apps/web/src/i18n-ru.ts` / `i18n-kk.ts`).

- Override L11–L13 (e.g. clearance should exclude hard clashes).
