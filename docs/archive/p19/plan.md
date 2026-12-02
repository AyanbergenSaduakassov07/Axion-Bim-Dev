# P19 plan — R6 analysis, R7 concept authoring, R8 operational twin

Drafted 2026-11-21 on private main 5842074. Lead: Claude; planning partner: Codex (read-only draft, reviewed
and edited by the lead). Status: **proposal — no implementation until the owner approves one contract**.
R6, R7 and R8 are independent projects (orchestration guide, P19 rows); finishing one authorizes none of
the others.

## Recommendation

| Order | Project | Why | Blocked on (owner) |
|---|---|---|---|
| 1 | **R7 concept authoring** | Closes a visible loop with one new generator plus existing upload, audit, edit and certificate services; synthetic briefs can drive development. | Pilot user, the decision the concept supports, and the IFC authoring tool used for the editability check. |
| 2 | R6 bounded analysis | One closed-form beam case is technically small, but readiness depends on an engineer-reviewed scope and benchmark. | Jurisdiction, intended use, beam case, named qualified engineer, independent tool and tolerances. |
| 3 | R8 operational twin | Needs a real asset owner, data rights and a measurable baseline before any code is worth writing. | Sponsor, inspector, inspection workflow, asset-ID register, data rights. |

## R7 — concept authoring (first slice)

**Outcome.** A BIM coordinator fills a typed brief for a one-storey rectangular envelope, confirms the shown
assumptions, and gets an IFC4 model (one storey, four walls without openings, one slab) that goes through
the normal audit pipeline, can be edited and undone through P17, and is labelled **Concept only**
everywhere it appears.

Lead change to the draft: the first slice takes a **structured brief form**, not free text. Turning a prompt
into a brief is slice 2 and reuses the existing copilot path (egress off by default, D-55 rules), so slice 1
needs no parser and no model call.

**Contract (to freeze in `docs/archive/p19/r7-contract.md` after approval).**
- `ConceptBriefV1`: `name`, external `length_m`, `width_m`, `wall_height_m`, `wall_thickness_m`,
  `slab_thickness_m`; finite, positive, inside agreed ranges, positive interior footprint. Assumptions
  returned with it: slab below floor level, no openings, material unspecified.
- Generator: `generate_ifc(brief: ConceptBriefV1) -> bytes`, deterministic GlobalIds from the brief
  (same brief, same bytes), patterns from `tests/fixtures/factory.py::build` / `_add_geometry`. Concept label
  and assumptions written into `IfcProject.Description`, so a download carries them.
- API: `POST /api/v1/projects/{id}/concept-models` with a confirmed brief → `202 {model_id, job_id}`;
  intake reuses `services/uploads.accept_revision` and the `pipeline` job kind. Same brief and name replays
  the existing job; a different brief under the same name → 409. Editor role required.
- Migration 0020: nullable `models.concept_manifest_json` (brief, assumptions, generator version, actor).
  Concept models never receive a delivery certificate (`services/certificates.py`), and audit findings for
  deliberately absent data stay visible.

**Known answers.** 8 × 6 m external, 3 m walls, 200 mm walls, 150 mm slab: five elements on one storey,
interior footprint 42.56 m², wall solids 16.32 m³, slab 7.20 m³ (hand arithmetic, checked by the lead).
Schema validation passes; unique GlobalIds; containment and placements asserted; P17 property edit and
undo round-trip keeps GlobalIds and the label. Invalid dimensions → 422; viewer → 403; outsider → 404.

**Gate.** The pilot user reopens the export in the agreed authoring tool and edits a generated wall
(recorded evidence, owner-run).

**Split (disjoint files).**

| Owner | Files |
|---|---|
| Codex, `agent/p19-codex-concept-gen` | new `src/axiom/concept.py`, new `tests/test_concept_generator.py` |
| Claude, `agent/p19-claude-concept-api` (after the generator merges) | `docs/archive/p19/r7-contract.md`, migration 0020, `repo/tables.py`, new `services/concepts.py`, new `api/concepts.py` + router registration, `services/certificates.py`, report label, web form + label (`apps/web/src/pages/`), generated API types, `tests/test_api_concepts.py`, `apps/web/e2e/concepts.spec.ts` |

**Non-goals.** Free-form building generation, openings, roofs, structural design, geometry editing in
Axiom, construction documents.

## R6 — bounded analysis (first slice, scope only)

Simply supported, prismatic steel beam under uniform load, on one `IfcBeam` of an immutable revision.
Every engineering input (E, I, supports, loads, combination factors) is entered explicitly; nothing is
inferred from IFC except the axis and span, and missing inputs return `insufficient_data` with the missing
fields. Separate `analysis_runs` table, closed-form solver, no new dependency, result kept apart from MHI.

Development known answer (hand calculation, checked by the lead): 6 m span, 12 kN/m, E = 200 GPa,
I = 8·10⁻⁵ m⁴ → reactions 36 kN each, midspan moment 54 kN·m, deflection 12.656 mm. Qualification needs
the engineer's independent runs with recorded tool version and tolerances.

Prerequisite fix: `repo/revisions.py:178` `load_element` returns the first of duplicate GlobalIds; R6 and R8
must reject ambiguous matches instead.

## R8 — operational twin (scope only)

One recurring condition inspection for one asset class at one facility: asset register keys, explicit
asset-to-element bindings per revision (rebinding is a human action), timestamped observations kept on the
binding they were made against. Benefit metric: median time to find and record the right inspection versus
the customer's current workflow, plus wrong-asset entries. No sensors, time series, alerts or CMMS sync.
Synthetic data only until the owner confirms rights, storage and deletion terms.

## Owner questions

1. R7: who is the pilot user, what decision does the concept support, and which IFC authoring tool must
   reopen and edit it? (Proposed default: one BIM coordinator checking envelope dimensions; tool to name.)
2. R7: may confirmed briefs and generated IFCs be kept in the private pilot? (Default: synthetic only.)
3. R6 (when wanted): jurisdiction, intended use, beam case, and the qualified engineer who approves scope,
   reference tool and tolerances. No default.
4. R8 (when wanted): sponsoring asset owner, inspector, inspection workflow and its current baseline. No default.
