# P24 wave 3 contract — frame solver aid, project pages (frozen 2026-12-02)

Same rules as [wave 1](contract-wave1.md).
Base: `main` after the wave 2 merge. Plan: [plan.md](plan.md).

## T8 — plane frame solver aid (C3)

Owns:
- `src/axiom/frame_analysis.py` (new)
- `src/axiom/services/frame.py` (new)
- one route in `src/axiom/api/routes_inspect.py`
- `tests/test_frame_analysis.py` (new)
- the "Frame aid" panel in `apps/web/src/pages/Calculations.tsx`, plus i18n

Solver choice: no new dependency. A linear-elastic 2D direct stiffness method in numpy, which is already a dependency: 3 DOF per node, Euler–Bernoulli members.
- PyNiteFEA (MIT) would add scipy. Revisit it when 3D or plates are needed.
- shortcut: plane frames only, upgrade to PyNite for 3D.

1. `solve_frame(nodes, members, supports, loads)` returns:
   - node displacements
   - support reactions
   - member end forces (N, V, M) in local axes
   - max |M|, |V| and |N| per member
   Loads: nodal forces/moments, and member UDL in the local y direction. SI units in and out (m, N, N·m, Pa, m⁴, m²). It is pure, with method id `frame2d-v1`.
2. It refuses with a clear error on a mechanism: a singular stiffness matrix, or no supports.
3. Known answers, each to 1e-6 relative:
   - Simply supported beam under UDL: R = wL/2, M_mid = wL²/8, δ = 5wL⁴/384EI. It matches `beam_analysis.solve_beam`.
   - Cantilever with a tip load: M = PL, δ = PL³/3EI.
   - Propped cantilever under UDL: R_prop = 3wL/8.
   - Fixed–fixed beam under UDL: M_end = wL²/12.
   - Portal frame with a lateral load: sum of horizontal reactions = applied load, and global equilibrium.
4. Input comes either from a T4 analysis model (2D when all nodes are coplanar; otherwise "3D model: plane solver not applicable") or from a form: nodes table, members table (E, A, I), supports, loads.
5. `POST /projects/{id}/frame-analysis` returns the result. It does not save it. The web panel can save a result as a draft calculation in the T2 register: method `frame2d-v1`, with key results.
6. Every surface says "Engineering aid, not a code check. Linear elastic, small displacements, no buckling, no load combinations unless entered."

## T9 — project pages (U3)

Owns:
- `src/axiom/repo/pages.py`, `src/axiom/services/pages.py`, `src/axiom/api/routes_pages.py` (all new)
- one migration
- `tests/test_pages.py`
- `apps/web/src/pages/ProjectPages.tsx` (new)
- the Docs ribbon tab, the route, i18n
- `apps/web/e2e/pages.spec.ts`

1. Table `project_pages`: id, project_id, parent_id (nullable, for a page tree), title, body (Markdown), created_by, updated_by, timestamps. CRUD under `/projects/{id}/pages`, using the editor/owner roles from P21. Edits go to the project audit log.
2. Notion-style editing:
   - The left page tree is drag-free: "new page" and "new subpage".
   - The editor is Markdown, with a live preview, and supports `/` commands: heading, list, checklist, table, divider, callout.
   - Mentions: `@finding:ID`, `@element:GUID`, `@clash:ID`, `@calc:ID` render as links into the app.
   - Render with the existing Markdown renderer if there is one; otherwise a sanitising renderer. Never use raw `dangerouslySetInnerHTML` on unsanitised text.
3. A page never changes the gate, the score or findings.
4. E2E: create a page, add a checklist and an `@calc` mention, then reload and see it rendered.
