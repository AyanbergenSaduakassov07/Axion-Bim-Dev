# P21 UI overhaul: engineering workstation (2026-11-27)

Goal: the web app should feel like a desktop BIM/CAD tool a civil engineer already knows
(Revit ribbon and Project Browser, AutoCAD command line), with a ChatGPT-style prompt for
concept drafting and the copilot. The brand is the landing's (docs/landing/brand-plan.md):
ink and cobalt, Inter plus a mono for data.

## Direction

- **Chrome is dark graphite, the work surface is light.** Title bar, ribbon tabs and status bar
  use the `chrome-*` tokens. Pages sit on a light grey drafting canvas (`bg`) in white panels.
- **Dense, precise, tabular.** 13–14 px UI, mono for numbers, ids, units and labels. No
  marketing hero blocks or gradient blobs inside the app.
- **One accent.** Cobalt marks the primary action and the active location; severity colours only
  ever mean severity.

## Tokens (apps/web/src/index.css `@theme`)

Use the Tailwind classes these generate (`bg-panel`, `text-muted`, `border-line`, `bg-chrome`, …).
Never use raw hex values or Tailwind palette colours (`gray-500`, `blue-600`) in components.

| token | use |
|---|---|
| `bg` | canvas behind panels (light grey, faint drafting grid) |
| `panel` | white panel / table surface |
| `raised` | table header, hover row, secondary button |
| `line` | 1 px borders and row rules |
| `fg` / `muted` | text / secondary text (both pass WCAG AA on `bg` and `panel`) |
| `accent` / `accent-fg` | cobalt primary action, active tab, links |
| `accent-soft` | selected row or tab background |
| `chrome`, `chrome-2`, `chrome-line`, `chrome-fg`, `chrome-muted` | dark shell surfaces and text |
| `sev-*`, `ok`, `ne` | severity, passed, not evaluated (hatched) |

Fonts: `font-sans` is Inter Variable, `font-mono` is Geist Mono Variable (both self-hosted via
@fontsource, no CDN).

## Shell (apps/web/src/shell/*)

```
┌ title bar ── ◇ axiom │ Project ▸ Model ▸ r3 ───────────── EN RU KK · Account · Sign out ┐
├ ribbon (revision pages) ─ Quality │ 3D model │ Quantities │ Query │ Revisions ──────────┤
│ Project   │                                                                              │
│ Browser   │   page content on the drafting canvas                                       │
│ (tree)    │                                                                              │
├ command line ── Command: _  (quality, 3d, qto, query, upload, help, or ask Axiom) ───────┤
└ status bar ── API ok · SI units (m, m², m³) · r3 IFC4 · v0.x ───────────────────────────┘
```

- **Project Browser** (left, lg+): projects → models → revisions → views, like Revit's.
  It collapses, and it is hidden below lg.
- **Ribbon**: the revision tabs (`RevisionNav`) styled as ribbon tabs with icons.
- **Command line**: an AutoCAD-style input. A known command navigates. Any other text goes to
  the project copilot (`/projects/:id/copilot?q=`). Up/down arrows recall history.
- **Prompt composer**: the concept "Describe the concept" box is a large rounded composer with
  a send button inside, the way ChatGPT's is.

## Page rules (for every page)

- Keep every visible string, label, role and aria name. The e2e suite selects by them.
  Restyle markup and classes only. Adding wrappers is fine.
- Page header: `h1` at text-base/semibold, plus a mono sub-line for ids and dates where useful.
- Panels use `Panel` from ui.tsx. Tables use the `table` classes from ui.tsx (sticky raised
  header, mono numeric cells right-aligned, row hover `bg-raised`).
- Numbers are always `font-mono tabular-nums` and right-aligned; units are muted.
- Severity is shown with an icon and a word, never by colour alone.
- Keep the focus rings and reduced-motion handling. Hit targets are at least 32 px on desktop
  controls.
