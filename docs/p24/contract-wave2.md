# P24 wave 2 contract — analysis import, calculations page, inspector panel, copilot dock (frozen 2026-12-02)

Same rules as [wave 1](contract-wave1.md).
Base: `main` after the wave 1 merge. Plan: [plan.md](plan.md).

## T4 — structural analysis model import (D4 + C2)

Owns:
- `src/axiom/structural.py` (new)
- one route added to `src/axiom/api/routes_inspect.py` (from T1)
- a fixture added to `tests/fixtures/domains.py`
- `tests/test_structural.py` (new)

1. `read_analysis(ifc)` returns, for each `IfcStructuralAnalysisModel`:
   - Name, predefined type and the orientation of its coordinate system.
   - Members: `IfcStructuralCurveMember` and `IfcStructuralSurfaceMember`, each with its id, name, end nodes, length, profile/material when present, and the physical element it represents. The physical element comes from `IfcRelAssignsToProduct`; it is `null` when absent.
   - Connections: `IfcStructuralPointConnection`, with coordinates and boundary conditions (the six fixity values, or spring stiffness, as given).
   - Load groups and cases: `IfcStructuralLoadGroup`, with type, action type, action source and coefficient. Combinations list their cases and factors.
   - Loads: `IfcStructuralPointAction` and `IfcStructuralCurveAction`, each with its member/connection, load group, and every component with units.
   - Results: `IfcStructuralResultGroup`, the load group it is for, and each member/connection reaction (`IfcStructuralPointReaction`, curve reactions, force/moment components).
   - Units come from the file's unit assignment.
   - Nothing is computed: values are reported as found.
2. The file has no analysis model → `{"models": []}`. Never raise on partial data; unknown or missing values are `null`.
3. `GET /revisions/{id}/structural` returns that read, using the same file cache and auth as T1. The inspector also gets a `structural` key: the analysis members linked to this element and their reactions.
4. Fixture: an IFC4 two-member portal leg and beam with:
   - two fixed supports
   - one point load of 10 kN on the beam in load case "LC1 Dead"
   - a combination "ULS 1.35·LC1"
   - one result group carrying a support reaction
   Known answers: member count, both supports fully fixed, load value and unit, combination factor 1.35, reaction values exactly as written.
5. Real check: report how many of the `demo/real` models contain an analysis model. The expected answer is 0 or few; say so.

## T5 — calculation register page (C1 web)

Owns:
- `apps/web/src/pages/Calculations.tsx` (new) and a small sibling form component if needed
- one route in `main.tsx`
- the ribbon's Calculate tab entries in `apps/web/src/shell/`
- i18n keys (RU/KK)
- `apps/web/e2e/calculations.spec.ts` (new)

1. A list per project:
   - Columns: title, discipline, method, clause (with `pending_source` shown as an amber "source pending" pill), status, linked elements count, updated.
   - Filter by discipline and status.
2. Create/edit form: title, discipline, method, clause, result rows `{name, value, unit}`, element GlobalIds (paste a list, or "add selected" when coming from the explorer), file attachments.
3. Status buttons follow the API rules. The checker can't be the author; the button shows the reason when disabled.
4. A banner on the page: "Calculations are a register. They never change the gate, the score or the findings."
5. E2E: create a calculation, attach a CSV, move it to checked (as a second user if auth is on, otherwise check the API error text), and see it in the list.

## T6 — inspector and properties panel (D1 web)

Owns:
- `apps/web/src/shell/PropertiesPanel.tsx` (new)
- `apps/web/src/shell/Inspector*.tsx` (new)
- the selection hook-up in the explorer page (one prop or event, nothing more)
- i18n keys
- `apps/web/e2e/inspector.spec.ts` (new)

1. Selecting an element in the viewer or the tree fills the right panel. It has Revit-style collapsible groups: Identity, Attributes, Type, each pset/qto (marked "from type" when inherited), Materials, Classification, Spatial, Systems, Ports and connected elements (each connected element clickable), Structural (from T4), and Calculations (linked via the T2 endpoint, with a "+ add calculation" link to T5 prefilled with the GlobalId).
2. A Systems tab in the left panel lists the revision's systems and geotechnics. Clicking a system isolates its members in the viewer.
3. E2E: select an element on the demo model, see its psets, click a connected element.

## T7 — copilot dock (U2)

Owns:
- `apps/web/src/shell/CopilotDock.tsx` (new)
- any refactor of `apps/web/src/pages/Copilot.tsx` needed to reuse its body; the `/copilot` route keeps working
- i18n keys
- `apps/web/e2e/copilot-dock.spec.ts` (new)

1. The dock is a right-side drawer, toggled with a ribbon button and `Ctrl/Cmd+J`, and it is available on every page.
   - ChatGPT-style thread: a message list, a composer with Enter to send and Shift+Enter for a newline, a stop button, and citations rendered as links to findings/elements.
   - It sends the current page context: the project, the revision and the selected element GlobalId.
2. Threads are kept per project in `localStorage`, wrapped in try/catch. The thread list holds up to 20 threads, with "new chat".
3. With egress off (403), it shows the existing disabled message, never an error stack.
4. E2E: open the dock, send a message, and see either the 403 message or a reply.
