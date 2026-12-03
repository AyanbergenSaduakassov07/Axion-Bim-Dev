# P23 wave 10 — scale and cancel follow-ups (frozen 2026-12-03)

Base: main d7dabdb. Lead: Claude. Merge order: T43 → T41 → T42.

## T41 (Codex) — findings cap and paging in SQL
Worktree `../axiom-bim-dev-p23-t41`, branch `agent/p23-codex-t41`.
Owned: `src/axiom/repo/audits.py`, `src/axiom/services/reports.py`, `src/axiom/report/__init__.py` (cap only),
`src/axiom/copilot/tools.py` (`findings` only), `src/axiom/api/routes.py` (report route call only), `src/axiom/cli.py`
(report call only), new tests `tests/test_report_cap_sql.py`.
- `reports.build(..., detail_cap: int | None = None)`: when set, load at most `detail_cap` findings per rule in SQL
  (window `ROW_NUMBER() OVER (PARTITION BY rule_id ORDER BY open-first, id)`), and set `findings_omitted` from a
  per-rule count. Output must equal today's `cap_detail(build(...))` exactly (same kept rows, same order, same
  `findings_omitted`). Callers pass `DETAIL_CAP` for json/html/bcf/bcf21 and `None` for csv/xlsx.
- `render` keeps calling `cap_detail` (idempotent safety net).
- Copilot `findings` tool: when status is None, exclude `pass` in SQL and page with SQL `limit/offset`; the total
  comes from a SQL count. Remove the `shortcut:` comment. Same tool output as today.
- Known-answer test: an audit with >cap findings for one rule, mixed pass/fail, proves equality with the old path,
  plus a copilot paging test.
Gate: `uv run pytest tests/test_report_cap_sql.py tests/ -k "report or copilot" -q`, ruff check + format.

## T42 (Codex) — copilot Stop cancels server work
Worktree `../axiom-bim-dev-p23-t42`, branch `agent/p23-codex-t42`.
Owned: `src/axiom/api/routes.py` (`copilot_query` only), `src/axiom/copilot/agent.py` (loop cancel check),
`src/axiom/copilot/__init__.py` (pass-through only), `apps/web/src/copilot/CopilotChat.tsx` (comment only), new test
`tests/test_copilot_cancel.py`.
- `copilot_query` becomes async: runs the existing sync `copilot.query` in a threadpool with a `threading.Event`;
  a watcher sets the event when `request.is_disconnected()`. The agent loop checks the event before each model
  call and each tool call and stops (no further model calls). A model call already in flight finishes.
- No change to the response schema, auth, consent or egress rules. Tests use the existing fake provider; no
  real model calls.
- Update the CopilotChat shortcut comment to state what remains (an in-flight model call is not aborted).
Gate: `uv run pytest tests/test_copilot_cancel.py tests/ -k copilot -q`, ruff check + format.

## T43 (Claude) — CI actions on Node 24
`.github/workflows/*.yml`: bump `actions/checkout`, `astral-sh/setup-uv`, `actions/setup-node` to their Node 24
majors. Gate: CI run green on push.

## T44 (Codex) — spaces as clearance zones (EX-15, Q7 remainder)
Worktree `../axiom-bim-dev-p23-t44`, branch `agent/p23-codex-t44`.
Owned: new `src/axiom/clash/zones.py`, `src/axiom/services/clash.py` (new mode only), the clash run route and its
request schema in `src/axiom/api/`, regenerated `apps/web/src/api/openapi.json` + `apps/web/src/api/schema.d.ts`
(`scripts/export_openapi.py`, `npm run gen:api`), new `tests/test_clash_zones.py`; extended 2026-12-03 on Codex request:
the clash job worker (pass `zone_names`), clash table metadata + one new migration (store `mode="zones"`, zone
names, and per-clash `kind` soft/hard + reason), and the clash response schemas.
- Lead decision (wave 3 open question): true containment, not bounding boxes. Use the ifcopenshell geometry tree the
  clash module already builds (`select(..., completely_within=True)` vs intersection).
- `mode="zones"`, with `zone_names: list[str] | None` (fnmatch globs on `IfcSpace.Name`/`LongName`; None = every
  space with a Body). Zones come from the first model of each pair, elements (IfcElement with Body, no openings,
  no spaces) from the second; a pair (m, m) works inside one model.
- An element completely within a zone → soft clash ("inside zone"); an element intersecting the zone but not within
  → hard clash ("crosses zone boundary"). Elements outside → nothing. Reuse the existing Clash record and the
  stored run shape; the zone's GlobalId is one side, the element the other.
- A pair with no matching zone → `not_evaluated` with a reason naming the globs, never an empty pass.
- Tests on a synthetic IFC built in the test (ifcopenshell.api): one space box, one element inside, one crossing,
  one outside; plus the no-zone reason.
Gate: `uv run pytest tests/test_clash_zones.py tests/ -k clash -q`, ruff check + format, openapi/schema regen diff
committed.

## Rules
Blocking checks unchanged; no gate/score change; no IFCs, secrets or provider calls in git or tests.

## T45 (Codex) — zones mode in the clash panel (follow-up to T44, added 2026-12-03)
Worktree `../axiom-bim-dev-p23-t45`, branch `agent/p23-codex-t45`.
Owned: `apps/web/src/pages/Clash.tsx` and the clash results table it renders, `apps/web/src/i18n-ru.ts` +
`apps/web/src/i18n-kk.ts` (new strings only), `apps/web/e2e/clash.spec.ts`, `apps/web/e2e/viewer-fixture.ts` if needed.
No backend or schema change (the API from T44 is final).
- Mode select gets "Spaces as zones". In zones mode: a "Zones from" model select and an "Elements from" model select
  (may be the same model), and an optional zone-name globs input (comma/space separated, empty = all spaces).
  Submit `{mode:"zones", model_pairs:[[zoneModel, elementModel]], zone_names: globs.length ? globs : null}`; no
  tolerance, clearance, ignore rules or class filters (hide those inputs).
- Run label: "Zones" plus the globs when set. Result rows show the kind: "Inside zone" (soft, muted tone) vs
  "Crosses boundary" (hard, warning tone), from `kind`; hard/clearance runs look as today.
- RU/KK translations for every new string.
Gate: `npx tsc --noEmit -p .`, `npm test`, `npx playwright test e2e/clash.spec.ts --workers=1` (mocked API is fine).

## T46 (Codex) — copilot page context as API fields (removes the CopilotChat prefix shortcut)
Worktree `../axiom-bim-dev-p23-t46`, branch `agent/p23-codex-t46`.
Owned: `CopilotQuery` in `src/axiom/api/schemas.py`, `copilot_query` in `src/axiom/api/routes.py` (pass-through only;
keep T42's cancel watcher intact), `src/axiom/copilot/` (context into the system prompt / tool defaults), `src/axiom/services/copilot.py`
(pass-through, added 2026-12-03 on Codex request), `apps/web/src/shell/CopilotDock.tsx`,
`apps/web/src/api/queries.ts` + `client.ts` (copilot hook/types only),
`apps/web/src/copilot/CopilotChat.tsx` and its API hook, regenerated `apps/web/src/api/openapi.json` +
`schema.d.ts`, new `tests/test_copilot_context.py`.
- `CopilotQuery` gains optional `revision_id: int | None` and `element_global_id: str | None` (22-char IFC GlobalId
  pattern). The route rejects a `revision_id` outside `project_id` (404, same as other cross-project reads) and an
  element without a revision (422).
- The agent gets the context as structured text in its system/context message (not in the user question), and tools
  that take a revision default to the context revision when the model omits it. Tools still never take a project
  from the model.
- The dock sends the fields instead of prefixing the question; delete the `shortcut:` comment. The 2000-char limit
  now applies to the user's words only.
- Tests with the existing fake provider: context reaches the model input; cross-project revision → 404; element
  without revision → 422; old clients (no fields) behave as today.
Gate: `uv run pytest tests/test_copilot_context.py tests/ -k copilot -q`, ruff check + format, openapi/gen:api diff
committed, `npx tsc --noEmit -p .`, `npm test`.
