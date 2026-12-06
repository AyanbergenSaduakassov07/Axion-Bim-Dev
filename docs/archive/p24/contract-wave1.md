# P24 wave 1 contract — IFC inspector and domains, calculation register, workspace shell (frozen 2026-12-02)

Same rules as [P23 wave 1](../p23/contract.md):
- One worktree per task (`git worktree add ../axiom-bim-dev-p24-tN -b agent/p24-tN`).
- Each task changes only the files it owns.
- Every task ships known-answer tests and leaves CI green (`uv run ruff check . && uv run ruff format --check . && uv run pytest -q`; web: `npx tsc --noEmit -p . && npm test`, plus e2e for T3).
- The lead merges T1 → T2 → T3. Never run `ruff format .`; format only the files you own.

Base: `main` at the commit that adds this file. Plan: [plan.md](plan.md).

## T1 — IFC inspector, MEP systems, geotechnics (Codex or Claude)

Owns:
- `src/axiom/inspect.py` (new)
- `src/axiom/services/inspect.py` (new)
- one router file `src/axiom/api/routes_inspect.py` (new), plus its single include line
- `tests/test_inspect.py` (new) and `tests/fixtures/domains.py` (new)

1. `inspect_element(ifc, global_id)` returns everything below. It is pure and reads an opened ifcopenshell file:
   - the class and every direct attribute (entity refs as `{class, step_id, global_id?}`)
   - all psets and qtos, from the occurrence and from its type, with source marked
   - material layers/profiles
   - classification refs
   - its spatial container and aggregate parent/children
   - systems it belongs to (`IfcRelAssignsToGroup` → `IfcSystem`/`IfcDistributionSystem`/`IfcBuildingSystem`)
   - ports and connected elements (`IfcRelNests`/`IfcRelConnectsPortToElement`, `IfcRelConnectsPorts`)
2. `list_systems(ifc)` returns each system's name, predefined type and member GlobalIds.
3. Geotechnics (IFC4X3): `IfcBorehole`, `IfcGeomodel`, `IfcGeoslice` and `IfcGeotechnicalStratum` come through `inspect_element`. `list_geotechnics(ifc)` returns each borehole with its strata, top/bottom levels when present, and psets. On IFC2X3/IFC4 it returns `[]` and never raises.
4. API, auth-scoped like the other revision routes. Each opens the revision's stored file, caches one opened file per worker, and returns 404 on an unknown id:
   - `GET /revisions/{id}/elements/{global_id}/inspect`
   - `GET /revisions/{id}/systems`
   - `GET /revisions/{id}/geotechnics`
5. Fixtures in `tests/fixtures/domains.py`, built with the ifcopenshell API:
   - an IFC4 duct system with 3 segments and 2 connected ports
   - an IFC4X3 borehole with 2 strata
   - The known answers: system members, port neighbours, strata count and order.
6. Real check: report the systems count on the Office MEP model in `demo/real/data/files`, if present. The report states the number; the test does not depend on it.

## T2 — calculation register, backend (Codex or Claude)

Owns:
- `src/axiom/repo/calculations.py` (new)
- `src/axiom/services/calculations.py` (new)
- `src/axiom/api/routes_calculations.py` (new), plus its include line
- one Alembic migration
- `tests/test_calculations.py` (new)

1. Table `calculations` with these columns:
   - `id`, `project_id`, `title`, `discipline` (`structural|geotechnical|mep|civil|other`)
   - `method` (free text, e.g. "Lira-SAPR 2024 frame model")
   - `clause` (free text), `clause_source` (`engineer_entered|pending_source`)
   - `status` (`draft|checked|approved`), `element_global_ids` (JSON list), `results_json` (list of `{name, value, unit}`)
   - `created_by`, `checked_by`, `approved_by`, timestamps
   - Table `calculation_files` holds attachments stored by sha256 under the data dir, like the IDS files.
2. Status moves only draft → checked → approved, and the checker can't be the author. Any edit after checked returns the status to draft and logs it in the project audit log. Approvals are owner/editor only (P21 roles).
3. Empty `clause` ⇒ `clause_source = pending_source`, shown as such. A calculation never touches the gate, the score or findings: a test asserts the gate result is identical with and without calculations.
4. API endpoints:
   - CRUD under `/projects/{id}/calculations`
   - `POST …/{cid}/files` for attachments: PDF, XLSX, CSV, TXT, `.lir`/`.s2k` and other text/binary up to 50 MB, with the existing upload size guard
   - `GET /revisions/{id}/elements/{gid}/calculations`: calculations linked to an element, matched by GlobalId across revisions
5. Regenerate the OpenAPI client (`scripts/export_openapi.py`, `npm run gen:api`). There is no web page in this task.

## T3 — workspace shell (Claude)

Owns:
- `apps/web/src/shell/` (new)
- `apps/web/src/main.tsx` (layout wiring only)
- `apps/web/src/index.css` (tokens only, no colour change)
- `apps/web/e2e/shell.spec.ts` (new)
- i18n keys for the strings it adds

1. Layout:
   - A top bar with the brand and the ribbon tabs Home, Model, Quality, Coordinate, Calculate, Docs. Each tab is a row of large icon buttons that route to the existing pages. Calculate and Docs show "coming in wave 2".
   - A collapsible left tree (project → models → revisions) and a collapsible right properties panel.
   - The centre keeps the current routes. Every existing URL still works.
2. Command line at the bottom, plus a palette on Ctrl/Cmd+K:
   - Commands are typed with AutoCAD-style aliases: `FIT`/`Z E`, `SECTION`, `MEASURE`/`DI`, `ISOLATE`, `HIDE`, `CLASH`, `QUALITY`, `QUERY`, `QTO`, `REV`.
   - A command that needs the viewer is disabled with a reason when no viewer is open.
   - A pure `parseCommand` gets a unit test.
3. Keep the brand tokens in `index.css`: Geist/Geist Mono, paper, ink, the orange accent. Dense Autodesk-like spacing, keyboard focus visible, AA contrast.
4. E2E: the 37 existing flows stay green. New tests:
   - Ctrl+K → `FIT` on the explorer
   - the left tree navigates to a revision
   - the ribbon reaches each page

## Not in wave 1

- Structural analysis model import (D4), the calculation web page, the copilot dock (U2) and project pages (U3): wave 2.
- The frame solver (C3): wave 3.
