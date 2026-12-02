# P23 wave 7 contract — pilot follow-ups (frozen 2026-12-02, merged 2026-12-02)

Same rules as [wave 1](contract.md): one worktree per task, owned files only, known-answer tests, green CI (`uv run ruff check . && uv run ruff format --check . && uv run pytest -q`; web: `npx tsc --noEmit && npm test` in `apps/web`), lead merges. After any API change: `uv run python scripts/export_openapi.py && (cd apps/web && npm run gen:api)`.
Base: `main` at the commit that adds this file. Source: [pilot e2e assessment](../assessment/2026-12-01-pilot-e2e.md) "Findings, ranked" and "Next (proposed wave 7)".

Not in this wave: P1 gate *policy* (owner decision), S1 KZ MEP packs (blocked on СП РК texts), P7 (done 2026-12-01).

Merge order: T27 → T28 → T29 → T30. Later branches rebase on main before merge.

## T27 — findings volume (P3)

Why: the duplex plumbing audit has 224,303 `bSI-IFC106` warnings; `/findings` returns 219 MB, the BCF export takes 250 s, and the browser holds every finding.

Owns: the `list_findings` route in `src/axiom/api/routes.py`, `findings()` in `src/axiom/services/browse.py`, `src/axiom/repo/audits.py` finding loads (if needed), report builders under `src/axiom/report/` and `src/axiom/services/reports.py` (detail cap only), `apps/web/src/api/queries.ts` (`useFindings` and new hooks), `apps/web/src/pages/FindingsTable.tsx`, the findings parts of `Quality.tsx`, `Overview.tsx` and `shell/Inspector.tsx`, tests.

1. `GET /audits/{id}/findings` gains `limit` (1–1000), `offset` (≥0) and `global_id`. Without `limit` the old behaviour stays (CLI/tests), but the web never calls it without one. Response header `X-Total-Count` holds the filtered total. Filter and slice in SQL where the repo allows; at least never localize or serialize more than the page.
2. New `GET /audits/{id}/findings/groups`: one row per (rule_id, severity, status, category) with `n`, the rule's source (as in `finding_sources`), and one sample message. Sorted by severity then `n` desc. Same filters as (1).
3. Quality findings view shows groups first; expanding a group pages its findings (50 per page). Inspector asks only for the selected element (`global_id`). Overview uses counts, not the full list.
4. JSON, HTML and BCF reports keep every count but cap per-rule detail at 200 findings, with a visible "N more of rule X not listed; see the app" line. CSV stays complete (it is the raw export). Test: a synthetic audit with 1,000 findings of one rule yields 200 BCF topics + the note.
5. Tests: pagination totals, group counts sum to the total, `global_id` filter, report cap.

## T28 — gate explanations (P1 message, P10, P13)

Owns: `src/axiom/score/gate.py` (reason payloads only, never decisions), `src/axiom/services/gate.py`, `apps/web/src/pages/gate-reasons.ts` (+ test), `src/axiom/coordination.py`, `src/axiom/api/clash.py` and the clash service it calls (reason field only), i18n strings for these, tests.

1. P1 "decidable after": `required_checks_incomplete` already lists `rule_ids`. Add per rule a `missing` hint drawn from the stored results: the outcome (`insufficient_data`, `error`, truncated evidence) and the count of elements affected, e.g. "QTO-002: quantities missing on 111 elements", "IFC-SCHEMA: evidence truncated at 500 violations". The web shows "Decidable after: …" as a list under the undecided gate. Decisions do not change; a test asserts identical decisions before/after on the existing gate fixtures.
2. P10 sentinel site: flag a georeference whose lat/long is within 0.05° of a known exporter default (Revit default Boston 42.3584 N, 71.0598 W and the pilot's 42.41 N, −71.26 W — find Revit's real default in the corpus/tests; do not invent others) or exactly 0/0. Result `warn` with "site coordinates look like an exporter default", in coordination checks. Known-answer tests.
3. P13: clash `not_evaluated` carries a `reason`: `no_element_pairs` (no IfcElement with geometry in either side) or `unsupported_classes` (list the classes found). Shown in the clash dialog.

## T29 — pack labels and audit-time pack versions (P6, P11)

Owns: the provenance service behind `finding_sources` (find it from `services/browse.py`), the "Requirements checked" block in `apps/web/src/pages/Quality.tsx`, the label helper that builds "IDS … · specification …", i18n, tests.

1. P6: a finding from a standards pack (e.g. KZ `kz-itz`) is labelled with the pack's title and version and the clause (e.g. "KZ ИТЗ 0.2 · СП РК 1.02-114 Прил. Е.1"), not "IDS Structural basic · specification kz-itz…". "Requirements checked" lists every pack and IDS the audit actually evaluated.
2. P11: the label and the "Requirements checked" list use the pack id/version/hash recorded **in the audit**, not the pack file on disk. When the disk version differs, show "audited with KZ 0.1; current 0.2" plus a "Re-audit" action that uses the existing audit request flow.
3. Tests: an audit stored with pack 0.1 still shows 0.1 after the pack file becomes 0.2.

## T30 — large-model viewer and P24 follow-ups (P5)

Owns: `apps/web/src/viewer/*`, `apps/web/src/shell/activeViewer.ts`, the copilot dock component, the `@calc` mention renderer (`apps/web/src/pages/pageMarkdown.ts`) and the calculations route it links to, the keyboard shortcut handler, tests.

1. P5: the 73 MB hospital froze Quality Center → 3D. Measure first (element count, triangle count, time to first frame) on the largest local model available. Then: above a threshold (pick it from the measurement, as a named constant) show a notice and load storey-by-storey or by discipline instead of the whole model; the UI stays responsive (no long task > 1 s during load, checked with `performance` marks in a unit or e2e test). Keep envelope fit and ground clamp from 13527a0.
2. `@calc:ID` links open that calculation (deep link with the id selected), not just the list.
3. Copilot Stop aborts the in-flight request (`AbortController`); the server side sees a closed connection. Note in code if the server keeps computing.
4. The copilot shortcut is Ctrl+J only on macOS (`⌘J`); on Windows/Linux use a non-conflicting chord (Ctrl+Shift+K? check browser defaults) and show it in the tooltip.

## Open for the owner

- **P1 policy — decided 2026-12-02 (lead, owner delegated):** the gate stays undecided while any required check lacks input. A required check that did not run is unverified, not passed; accepting on it would misstate what was checked. Projects that do not need a rule remove it from their required set (existing policy), they do not downgrade it. T28's "Decidable after" list is the fix for "reads as broken".

## Merged 2026-12-02 — known limits

- Reports still load every finding before capping; the copilot `findings` tool still loads the full list (marked `shortcut:` in code).
- The grouped findings view dropped column sorting, the class filter and name search; GlobalId search is exact. Bulk actions apply to expanded groups only.
- Staged viewer loading has unit tests and measurements, but no browser run on the hospital yet.
- T29's "outdated" flag also fires when pack content changes under the same version.
- The Revit Boston sentinel is from the pilot observation, not a corpus fixture; P13 reasons not re-run on the IFC4.3 infra files.
