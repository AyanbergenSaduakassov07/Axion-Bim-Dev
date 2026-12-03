# P23 wave 11 — follow-ups (frozen 2026-12-03)

Base: main 410ec50. Lead: Claude (merges, pushes). Codex never commits, merges or pushes; it may not bind e2e ports.

## T47 (Claude) — zones results coloured soft vs hard in the 3D clash view
`apps/web/src/viewer/*` clash highlighting and the clash focus caller only. Soft ("inside zone") uses a muted
tone, hard ("crosses boundary") the existing clash colour. Hard/clearance runs look as today.

## T48 (Codex) — copilot Stop cancels the in-flight provider call
Worktree `../axiom-bim-dev-p23-t48`, branch `agent/p23-codex-t48`.
Owned: `src/axiom/copilot/agent.py` (model-call site only), `src/axiom/copilot/gemini.py`, the client factory in
`src/axiom/services/copilot.py`, `apps/web/src/copilot/CopilotChat.tsx` (the `shortcut:` comment only), new
`tests/test_copilot_inflight_cancel.py`.
- Today T42's `threading.Event` (cancel_event ContextVar) stops the loop before the next model/tool call; a model
  call already in flight runs to completion. Make the in-flight call stop too, for every provider the factory
  returns (Anthropic SDK, OpenRouter, Gemini). Preferred: stream the response and stop reading when the event is
  set (Anthropic `client.messages.stream`, closing the stream aborts the HTTP request); for providers without
  streaming, a request timeout slice or a socket close the event triggers. Pick the simplest that truly aborts.
- On cancel the loop returns its existing "cancelled" outcome; no partial answer is stored or cited.
- Answers, citations, tool use and the response schema are unchanged when nobody cancels.
- Tests with fakes only (no real provider, no network): a fake streaming client proves the call stops within
  one chunk after the event is set and that no further model call happens; the non-cancel path is unchanged.
- Replace the CopilotChat `shortcut:` comment with the remaining truth (or delete it if nothing remains).
Gate: `uv run pytest tests/test_copilot_inflight_cancel.py tests/ -k copilot -q`, `uv run ruff check . && uv run ruff format --check .`.

## T49 (Codex) — IDS diff keeps specifications that share an identifier
Worktree `../axiom-bim-dev-p23-t49`, branch `agent/p23-codex-t49`.
Owned: `src/axiom/ids/diff.py`, its existing tests, new `tests/test_ids_diff_duplicates.py`.
- Today two specifications sharing an identifier (or, without one, a name) collapse to the last, so a change or
  removal in the first is silently lost. Key duplicates by (identifier-or-name, occurrence index) so each one is
  matched to the same-numbered occurrence in the other file. Output shape unchanged; a duplicate's `key` gains a
  stable suffix only when the base key repeats (e.g. `SPEC-1#2`). Unique keys keep today's output exactly.
- Remove the `shortcut:` comment.
- Known-answer tests: duplicate ids where only the first changes; one duplicate removed; unique files unchanged.
Gate: `uv run pytest tests/ -k ids -q`, ruff check + format.

## Rules
No IFCs, secrets or provider calls in git or tests. Blocking checks unchanged.
