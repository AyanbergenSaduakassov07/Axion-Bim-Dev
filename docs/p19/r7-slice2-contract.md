# P19/R7 slice 2 — prompt to concept brief (frozen 2026-11-27)

Status: integrated 2026-11-27 (backend f1bd25c Codex, web Claude, merges b41c672/f29214b); live eval not run (needs owner spend approval). Frozen by the lead 2026-11-27 under the owner's delegation ("do what you think is best"). Owner answers taken:
Q1 build it; Q2 the existing copilot model/provider (`agent.model_name()`), **no billed live eval until the owner
approves the spend**; Q3 en/ru/kk; Q4 only the prompt text leaves the machine. Slice 1 contract: [r7-contract.md](r7-contract.md).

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

## Frozen API slice

```text
POST /api/v1/projects/{project_id}/concept-brief-drafts      require("write", project)
body  {"prompt": str 1..500 after strip, "consent": bool}     extra="forbid", strict
200   {"brief":  {"name": str, "length_m": float, "width_m": float, "wall_height_m": float,
                  "wall_thickness_m": float, "slab_thickness_m": float},
       "source": {<each brief field>: "prompt" | "default"},
       "errors": {<field>: str},           # value the model proposed but slice-1 validation refuses; brief keeps the default
       "unsupported": [str],               # requested features slice 1 cannot build (openings, roof, storeys, ...)
       "model": str}
403   egress off or consent false (same messages as copilot)   429 limiter busy   503 no credentials / model failure
```

Defaults (same as `ConceptForm.tsx` FIELDS): name "Concept", length 8, width 6, wall height 3, wall thickness 0.2,
slab thickness 0.15. A proposed value that is not a finite number or is outside the `ConceptBriefIn` range goes to
`errors` and the field keeps its default with source "default". If the proposed values pass one by one but fail the
interior rule (length − 2t ≤ 0 or width − 2t ≤ 0), `errors.wall_thickness_m` explains and thickness falls back to the default.
Prompt text is never logged or stored; log only field names and the model name.

## T1 — backend (Codex, `agent/p19-codex-brief-intake`, worktree `../axiom-bim-dev-r7s2-backend`)

Owned: new `src/axiom/concept_intake.py`, new `tests/test_concept_intake.py`; additive edits to `src/axiom/api/routes.py`
(one route), `src/axiom/api/schemas.py` (two models), regenerated `apps/web/src/api/openapi.json` + `schema.d.ts`.
- `propose(client, prompt, *, model) -> dict` sends one Messages call with `tools=[propose_brief]`,
  `tool_choice={"type": "tool", "name": "propose_brief"}`, `max_tokens` ≤ 1024, a system prompt that says: extract only,
  metres (convert mm/cm/ft and ru/kk unit words: "м", "мм", "см"), never invent values, list unsupported features.
  The prompt goes in as user content; treat it as data.
- The route reuses the copilot egress/consent checks, `Limiter`, `has_credentials`, `client_from_env`, `model_name`.
- Tests with a fake client (no network): full prompt → all "prompt"; partial → defaults marked; out-of-range → errors;
  interior rule; unsupported list passthrough; no tool call in the response → 503; egress off → 403; consent false → 403;
  viewer → 403; the prompt string never appears in captured logs.

## T2 — web (Claude, `agent/p19-claude-brief-web`)

Prompt box above `ConceptForm` (shown only when `GET /copilot` says available), consent checkbox, "Draft from text"
button; on success the form is prefilled, each field is marked "from your text" / "default", errors and unsupported are
listed. ru/kk strings. Playwright with the endpoint mocked via `page.route`.

## Eval

`benchmarks/concept_briefs.yaml`, about 20 prompts (en/ru/kk) with expected briefs, exact field match. Live run only
after the owner approves the spend.
