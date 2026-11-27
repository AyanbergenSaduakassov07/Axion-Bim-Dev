# P19/R7 slice 2 — prompt to concept brief (DRAFT, needs owner approval)

Status: draft by the lead, 2026-11-27. Nothing here is frozen or built. Slice 1 contract: [r7-contract.md](r7-contract.md).

## Outcome

A BIM coordinator types a short request ("a 12 by 8 m single-storey shed, 3.5 m walls") in en/ru/kk. Axiom
turns it into a `ConceptBriefV1` draft, prefills the existing concept form, and marks each field as **from
your text** or **default**. The user reviews and presses the existing "Create concept model" button. The
model never generates IFC; it only proposes brief fields. Slice 1 validation, generator, labels and audit
stay the single path to a model.

Non-goals: anything slice 1 cannot generate (openings, roofs, storeys, materials, non-rectangular plans).
Such requests return `unsupported` with the reason; the form stays empty.

## Lead decisions (proposed)

| ID | Decision | Reason |
|---|---|---|
| S2-1 | Model output is one forced tool call `propose_brief` with the brief fields (all optional) plus `unsupported: string[]`. No free-text answer is used. | Structured output; nothing to parse. |
| S2-2 | Server validates with `ConceptBriefV1.validate()`; out-of-range or missing fields are reported per field and left for the user, never clamped silently. | One validation path; no hidden guesses. |
| S2-3 | Missing fields get slice-1 defaults and are marked `default`; the response lists them. | Visible assumptions (R7 gate). |
| S2-4 | Same egress rules as the copilot (D-55): disabled unless `AXIOM_COPILOT_EGRESS` is on, each request carries `consent: true`; prompt text is not stored or logged; only the prompt leaves the machine (no project data). | Reuse the approved privacy rule. |
| S2-5 | Permission: `editor` on the project (same as creating a concept model). Rate-limited like copilot queries. | No new role. |
| S2-6 | Egress off → the prompt box is hidden and the form works as in slice 1. | Offline-first stays intact. |

## Proposed API

`POST /api/v1/projects/{id}/concept-brief-drafts` body `{prompt: str (1..500), consent: true}` →
`{brief: {field: number|string|null}, source: {field: "prompt"|"default"}, errors: {field: message},
unsupported: [str], model: str}`. 403 egress off, 422 validation, 429 throttle, 502 model failure (no retry loop).

## Split (after approval)

- **T1 Codex** (`agent/p19-codex-brief-intake`): `src/axiom/concept_intake.py` (prompt → tool call via the existing
  client factory in `copilot/agent.py`, ru/kk unit words in the system prompt), endpoint, tests with a fake
  client (no network): field mapping, defaults, per-field errors, unsupported, egress off, consent missing,
  prompt not logged.
- **T2 Claude** (`agent/p19-claude-brief-web`): prompt box above `ConceptForm`, prefill, "from your text /
  default" marks, unsupported notice, ru/kk strings, Playwright with a mocked endpoint.
- **Eval**: `benchmarks/concept_briefs.yaml`, ~20 prompts (en/ru/kk) with expected briefs; graded by exact field
  match. Live run is billed, so it runs only when the owner approves the spend.

## Owner questions (block freezing)

1. Approve the slice at all, or keep R7 at slice 1 until the pilot user exists?
2. Which model/provider and monthly budget for the live eval and use?
3. Languages for the eval: en/ru/kk all three, or en/ru first?
4. OK that only the prompt text leaves the machine (no project data)?
