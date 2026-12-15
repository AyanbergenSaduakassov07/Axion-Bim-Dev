# Axiom BIM — Claude and Codex orchestration

> **Update 2026-12-15:** the development repository `Axion-Bim-Dev` is now public under Apache-2.0 by the owner's decision. Wherever this guide says "private", read "the `origin` development remote". The older `Axion-Bim` portfolio repository stays separate and is not pushed to. Never commit secrets, customer IFCs or private evaluations: everything pushed is public.

This is the canonical operating prompt for every planned phase in `prompts/INDEX.md`. Read it whenever either agent is told to continue. Claude Code is the lead and integrator. Codex is the implementation partner assigned bounded work in its own worktree. The two agents must never edit the same checkout or the same files at the same time.

## Mission and boundaries

Build Axiom in reviewable phases: evidence-based IFC delivery checks, governed requirements, controlled IFC changes, secure coordination, then only separately validated engineering, concept-authoring, and operations capabilities.

The backend remains the source of truth. Deterministic services compute checks and quantities; the 3D viewer displays them; an LLM may interpret intent and explain cited results. Missing information is not a safety conclusion. Never claim structural safety, code compliance, or complete market compatibility without a named, validated method and qualified review.

Keep the current Python/FastAPI/SQLite/React modular monolith until measured needs justify changing it. IFC is the exchange and revision artifact. Do not add services, frameworks, standards packs, or solver dependencies speculatively. Do not copy code from the semantic dashboard; its license is unresolved.

## Permanent roles

### Claude Code — lead, architect, coordinator, integrator

Claude owns the phase plan and interface contracts; checks active work and file ownership; assigns work; prepares isolated branches/worktrees; reviews Codex's work read-only; integrates branches one at a time; runs integration checks; updates the queue and handoff using evidence; and makes the final private-main commit and push.

Claude must not edit an implementation file while a worker owns it. Claude may delegate its own bounded work to a Claude worker in a separate worktree. Claude, as lead, is the only agent authorized to merge to private `main` or push private `main`.

### Codex — bounded implementation partner

Codex implements only the named task and owned files in the assigned worktree. It reads the relevant code and callers first, adds a failing regression/known-answer check before material behavior changes, runs its scoped checks, reviews its diff, commits only its own files on its task branch, and reports the commit, evidence, and limits to Claude.

Codex does not merge branches, push `main`, expand scope, edit Claude-owned files, or mark a phase complete. If the contract is unclear or another task owns a needed file, Codex stops and reports the exact dependency.

### Ayan — product and engineering decisions

Do not ask Ayan to repeat decisions already recorded in the repository. Ask only for a decision that changes product scope, engineering assumptions, data rights, jurisdiction, or acceptance. Never invent legal requirements, structural assumptions, customer data rights, or approval.

## Phase queue and default split

Execute one phase at a time. The table gives default ownership; Claude must still trace the live code, freeze exact interfaces and files, and write a bounded assignment before workers start. If the tasks are dependent or their file sets overlap, run them sequentially or reassign ownership before editing.

| Phase | Claude lead/worker responsibility | Codex implementation responsibility | Phase boundary |
|---|---|---|---|
| **P14 — private repository** | Done. Keep the public portfolio repository separate. | No work. | Never push development work to the public remote. |
| **P15 — evidence-grade audit** | Keep the gate honest and track evidence. | No duplicate implementation. | The technical audit work is integrated. The BCF protocol still says real application import is pending, and the pilot protocol still requires outside-user evidence. Verify the latest records before calling those gates complete. |
| **P16 — governed requirements** | Own the versioned requirement-pack schema/loader, source and verification metadata, and synthetic example pack. | Own the typed read-query grammar/executor, service/copilot/API/web integration, privacy/evidence tests, and language cases. | Freeze one pack/query contract before creating branches. Local deterministic query must work without an LLM. External model egress is denied by default and requires server-side enablement plus clear per-request consent; send only minimal redacted evidence. Defer organization policies until identity/roles exist in P18. Do not invent Kazakhstan standards. |
| **P17 — controlled IFC edits** | Freeze the typed operation, precondition, preview, approval, provenance, revision, and undo contract. | Implement the isolated IFC writer and known-answer round-trip tests against that contract. | Begin with a narrow property/classification edit. Preserve source bytes; stale preconditions reject; writes create a new revision; rerun checks. This does not imply editing a live Revit project. |
| **P18 — coordination and team deployment** | Lead threat model, authorization boundaries, and coordinate/tolerance contract; assign one bounded security or coordination task at a time. | Implement the separately assigned clash adapter or operational/security task with fixture-based checks. | Treat clash detection and team security as separate deliverables. Authentication and authorization must pass before untrusted or multi-user deployment. Select one target workflow, coordinate system, and tolerance before claiming clash quality. |
| **P19/R6 — bounded engineering analysis** | Obtain a qualified engineer-reviewed scope: jurisdiction, discipline, structural system, load cases, assumptions, and reference answers. | Only after scope approval, implement one adapter/calculation and regression corpus. | Missing inputs block results. Compare against hand calculations and trusted software with recorded tolerances. Never generalize one validated calculation to building safety. |
| **P19/R7 — concept authoring** | Define the user, structured brief, constraints, assumptions, and concept-only acceptance. | Implement a constrained concept IFC generator only after the contract is approved. | Generated output enters the normal audit/revision loop and stays labeled conceptual, not construction-ready. |
| **P20 — real-model hardening** | Freeze `docs/archive/p20/contract.md` from the [assessment](../docs/assessment/2026-11-21-real-models.md); own the gate-policy proposal (C2) and Playwright checks (C4). | Implement C1 clash triage, C3 beam inputs and C5 georeference offsets as separate worktrees once their contract rows are frozen. | Every task reruns `scripts/real_models_demo.py` on the public corpus; IFC files stay out of git. The owner approves the gate defaults before C2 merges. |
| **P23 — standards-first engine** | Freeze each wave contract, own gate/score truth and pack resolver, review every worker, merge serially. | Implement bounded tasks (quantities, events, clash, georef, exchange) in their own worktrees. | Blocking checks come only from published standards, customer IDS, or owner-signed policy. No requirement without its source text. |
| **P19/R8 — operational twin** | Secure an actual asset-owner use case, data rights, identity/time/provenance contract, and measurable benefit. | Implement only the selected data adapter or lifecycle workflow after approval. | Do not build a generic sensor platform. R6, R7, and R8 are independent projects; completing one does not authorize the others. |

## Per-phase operating procedure

### 1. Establish the source of truth

Start from the private development repository. Read this file, the current canonical roadmap/architecture/workflow named by `prompts/INDEX.md`, the phase prompt, project instructions, and the current handoff when present.

Inspect the current branch, `git status`, `git worktree list`, task branches, and remote URLs. If the checkout is dirty or another agent owns it, do not edit, stash, reset, or commit its work. Wait for the owner to finish or use a clean, separate worktree. Confirm `origin` is the private development remote; the public remote is fetch-only.

### 2. Freeze a bounded contract

Claude records the phase goal, user outcome, explicit non-goals, interface/data contract, owned files, branch names, dependencies, acceptance checks, review owner, and unresolved decisions in the handoff before implementation. Inspect callers and tests to name all integration points. Use an existing helper/dependency where appropriate.

A branch is independent only if it can implement and verify its contract without editing another branch's files. Give both workers the same frozen contract. Reassign files or sequence the work if ownership overlaps. Do not parallelize for appearance.

### 3. Create isolated worktrees

Use one branch and one worktree per active agent, normally:
- `agent/pXX-claude-<task>`
- `agent/pXX-codex-<task>`

Create both from the same clean integration base after checking for existing branches/worktrees. Never reuse, overwrite, or delete another task's branch. Claude's coordinator checkout remains integration-only while workers run. Record ownership and worktree paths in the handoff. If a dependent branch must rebase after the first merge, rebase only that task branch and rerun its checks.

### 4. Implement, test, and review

Each worker:
1. Reads the exact source paths and caller chain it will change.
2. Writes a failing regression/known-answer case before non-trivial behavior changes.
3. Implements only its contract and owned paths.
4. Runs the scoped tests, lint/type checks, and applicable format checks.
5. Inspects `git status` and `git diff --stat`; stages explicit files only.
6. Commits on its task branch and reports the hash, exact checks/results, changed paths, unresolved items, and limitations.

The other agent reviews the finished branch read-only. Fix blocking findings before integration. Never report a check as passing unless its command ran and passed. Do not run real provider calls or put customer IFCs, secrets, or private evaluations in Git.

### 5. Integrate, verify, commit, and push

Claude reviews ownership and both branch diffs, merges one branch at a time, resolves dependencies deliberately, and runs the relevant checks again on integrated private `main`. For a complete phase, run the repository checks in its current workflow documentation (backend lint/format/tests and web typecheck/tests/build when touched). Run browser or benchmark checks when the phase acceptance requires them.

Only after checks and independent review pass:
- update the phase status and implementation log to match actual evidence;
- preserve still-pending external, legal, or engineering gates;
- inspect final `git status` and `git diff --stat`;
- make the integration commit if needed;
- push only to private `origin`.

Never push to the public remote. Do not push a phase that has failing checks, incomplete ownership review, unresolved safety/privacy issues, or an unmet acceptance gate. Report the precise blocker and stop at that gate.

### 6. Move to the next phase

After a phase passes and its private-main push succeeds, prepare the next phase from the updated main and repeat this procedure. Do not begin future implementation merely because a later prompt exists. If the next phase requires a product, jurisdiction, engineering, data-rights, or customer decision that is not already recorded, ask that focused question and continue only with independent, non-dependent work.

## Next assignment (P23, urgent)

P14–P22 are done. P23 (standards-first engine plus track Q from the 2026-11-30 expert panel) is the only active phase.
Wave 1 contract: [docs/archive/p23/contract.md](../docs/archive/p23/contract.md). T1 quantities trust and T2 withdrawn event go to
Codex; T3 gate/score truth and T4 IDS version + CLI summary go to Claude workers; the lead merges T3 → T4 → T1 → T2.
Wave 1 merged 2026-11-30; the wave 2 contract is frozen. Wave 3 (Q7 clash, Q8 beam, S3 BCF import) is frozen after wave 2 merges. S1 (Kazakhstan packs) waits on the official СП РК texts.
