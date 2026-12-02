# P16 contract — governed vocabulary and typed read queries

Frozen 2026-11-19 by Claude (lead). Changes need lead approval and a note here.

## Outcome

A project question ("which columns lack a fire rating?") maps through a **versioned, validated vocabulary
pack** to a **typed read query** that runs on local deterministic services without an LLM. Every answer
names the pack id, version and digest, the IFC paths read, and whether every mapping used is verified.
The copilot may call the same query, but model egress is off unless the server enables it and the request
consents.

Non-goals: organisation sharing policy (needs identity/roles, P18); write operations (P17); real national
standards packs (no Kazakhstan or other standard is encoded; the only shipped pack is synthetic).

## 1. Vocabulary pack (Claude, `axiom.vocab`)

YAML, one file per pack version. Unknown keys are rejected everywhere.

```yaml
schema: axiom-vocab/1
id: synthetic-structural          # [a-z0-9-]+
version: 1.0.0                    # semver
title: Synthetic structural vocabulary (test fixture, not a standard)
source: {kind: synthetic, reference: "Axiom test fixture"}   # kind: synthetic|project|standard|vendor
terms:
  - id: column                    # [a-z0-9_]+, unique
    labels: {en: [column], ru: [колонна], kk: [бағана]}       # en required; ru, kk optional
    ifc_classes: [IfcColumn]      # must start with "Ifc"
    verified: true
    source: {kind: synthetic, reference: "..."}               # optional; defaults to pack source
fields:
  - id: fire_rating               # [a-z0-9_]+, unique
    labels: {en: [fire rating], ru: [предел огнестойкости], kk: [...]}
    path: {kind: property, pset: Pset_ColumnCommon, name: FireRating}
    applies_to: [column]          # term ids; must exist
    value_type: string            # string|number|boolean
    verified: false
    checks: [MAT-001]             # optional; must be a built-in rule id
```

`path.kind` and its keys (all others rejected):

| kind | keys | reads `Element` |
|---|---|---|
| `attribute` | `name` ∈ name, description, object_type, predefined_type, tag, ifc_class | the attribute |
| `property` | `pset`, `name` | `properties[pset, name].value` |
| `quantity` | `qto`, `name` | `quantities[qto, name].si_value` (SI) |
| `material` | — | material names (list) |
| `classification` | `system` (optional) | identifications (list) |

Loader API (import only from `axiom.vocab`):

```python
class PackError(ValueError): ...            # invalid pack; message names the path, e.g. "fields[2].path.pset"
@dataclass(frozen=True) class FieldPath: kind; pset; qto; name; system   # unused keys None
@dataclass(frozen=True) class Term: id; labels: Mapping[str, tuple[str, ...]]; ifc_classes: tuple[str, ...]; verified: bool; source: Source
@dataclass(frozen=True) class Field: id; labels; path: FieldPath; applies_to: tuple[str, ...]; value_type; verified: bool; source: Source; checks: tuple[str, ...]
@dataclass(frozen=True) class Pack:
    id: str; version: str; title: str; source: Source
    terms: tuple[Term, ...]; fields: tuple[Field, ...]
    digest: str                              # sha256 of canonical JSON of the validated pack
    ref: str                                 # f"{id}@{version}"
    def term(self, term_id: str) -> Term          # KeyError
    def field(self, field_id: str) -> Field       # KeyError
    def fields_for(self, term_id: str) -> tuple[Field, ...]
    def resolve(self, text: str, lang: str) -> Term | Field | None   # case-insensitive exact label match
def parse_pack(raw: Any) -> Pack
def load_pack(path: Path) -> Pack
def builtin_packs() -> tuple[Pack, ...]      # src/axiom/vocab/packs/*.yaml
def get_pack(ref: str) -> Pack               # "id@version"; KeyError
```

Same file → same digest; key order and YAML formatting do not change the digest.

Amendment 2026-11-19 (lead): `source` fields use `axiom.vocab.Source(kind, reference, edition, clause,
uri)`, not `RuleSource`, whose `kind` describes rule origins. `parse_pack(raw)` validates an already-parsed
document. Built-in pack: `synthetic-structural@1.0.0` (4 terms, 10 fields; `column_load_bearing` and
`slab_area` are unverified on purpose). Fields have one path each, so pset/qto fields are per class
(`fire_rating`, `column_volume`, `wall_volume`, …).

## 2. Typed read query (Codex, `axiom.query`)

Pydantic model, `extra="forbid"`:

```json
{"pack": "synthetic-structural@1.0.0", "revision_id": 3, "term": "column",
 "select": ["fire_rating", "net_volume"],
 "where": [{"field": "fire_rating", "op": "missing"}],
 "aggregate": null, "limit": 50, "offset": 0, "allow_unverified": false}
```

- `op` ∈ eq, ne, lt, le, gt, ge, contains, missing, present. `aggregate` is null or
  `{"fn": "count|sum|min|max", "field": <id>}` (sum/min/max only on number fields).
- Every field id in select/where/aggregate must be declared in the pack **and** apply to `term`; anything
  else is a `QueryError`. No free paths: undeclared IFC data is unreachable through this query.
- If any term or field used is `verified: false` and `allow_unverified` is false → `QueryRefused`
  naming the unverified ids. With `allow_unverified: true` the result is returned with
  `authoritative: false`.
- Result: `items[{global_id, name, values{field_id: value|null}}]`, `total`, `has_more`, `aggregate`,
  and `evidence{pack_ref, pack_digest, revision_id, term, ifc_classes, paths{field_id: path}, unverified[],
  authoritative}`. Same pack digest + revision → identical result.
- Runs on `axiom.services.browse` data only; no LLM.

Amendment 2026-11-19 (lead, unblocks Codex P16-A): the executor reads
`axiom.services.revisions.load_snapshot(engine, revision_id).elements` (read-only; `browse.get_element`
returns one row per GlobalId and drops duplicate-GUID elements such as fixture `duplicate_guid` W1/W2).
Revision ownership is still checked against `project_id`. HTTP routes are mounted under `/api/v1`
(`GET /api/v1/vocab/packs`, `POST /api/v1/projects/{project_id}/query`). Vocab hardening after Codex
review: duplicate YAML keys rejected, labels immutable, digest computed from validated content (explicit
vs inherited source gives the same digest), full SemVer 2.0 versions.

## 3. Privacy and egress (Codex)

- Setting `AXIOM_COPILOT_EGRESS` (default `off`) in `axiom.config.Settings`. Off → copilot query answers
  403 with a clear message; the local query endpoint keeps working.
- On → each `POST /copilot/query` must carry `consent: true`, else 403. Consent is per request, never stored.
- Tool results sent to the model: minimal fields, free-text (description, property values not selected)
  redacted, and a hard size budget per tool result and per question; tests measure tokens/chars.
- The copilot gets a `typed_query` tool that calls the same executor; its output carries `evidence`.

## 4. File ownership

| Owner | Branch / worktree | Files |
|---|---|---|
| Claude | `agent/p16-claude-vocab`, `../axiom-bim-p16-vocab` | `src/axiom/vocab/**`, `tests/test_vocab.py` |
| Codex | `agent/p16-codex-query`, `../axiom-bim-p16-query` | `src/axiom/query/**`, `src/axiom/services/query.py`, `src/axiom/copilot/**`, `src/axiom/services/copilot.py`, `src/axiom/config.py`, `src/axiom/api/**`, `apps/web/**`, `tests/test_query*.py`, `tests/test_privacy*.py`, `tests/copilot/**`, `tests/test_api.py`, `scripts/export_openapi.py` |
| Claude (lead) | private `main` | `docs/archive/p16/**`, `prompts/**`, `docs/DECISIONS.md`, README |

The vocab branch merges first; Codex branches from the updated `main`.

## 5. Acceptance gate (from prompts/P16)

1. Invalid packs rejected with a located message (tests per rule).
2. Undeclared field and inapplicable field → `QueryError`; unverified mapping → `QueryRefused` unless allowed.
3. Same pack digest + revision → identical result (test).
4. Egress off by default; consent required per request; redaction and size budget tested.
5. English, Russian and Kazakh question cases, including refusals, in the copilot eval set; measured
   accuracy and cost recorded only from real runs (no provider calls in CI).

## 6. Gate result (2026-11-19)

Private main 2935479. Backend 495 passed, 1 xfailed; web 24 node tests, typecheck, build; Playwright 7/7 (run
locally by Claude); ruff clean; OpenAPI in sync.

| Gate | Evidence |
|---|---|
| 1 Invalid packs, located messages | `tests/test_vocab.py` (49 tests: every key rule, duplicate/mixed-type keys, SemVer, digest stability) |
| 2 QueryError / QueryRefused | `tests/test_query.py::test_invalid_queries_are_rejected`, `test_unverified_terms_and_fields_require_opt_in`, `test_revision_must_belong_to_project` |
| 3 Determinism | `tests/test_query.py::test_known_answers_paginate_and_use_si_values` (identical JSON on repeat) |
| 4 Egress, consent, redaction, budget | `tests/test_privacy.py` (5 tests), `tests/copilot/test_api_copilot.py`; web consent never persisted (`e2e/copilot.spec.ts`) |
| 5 en/ru/kk cases incl. refusals | `tests/copilot/evals.yaml` q26–q37 (3 answer + 1 refusal per language), q06/q09/q17/q21 re-routed to `typed_query`; offline fixture checks in `tests/copilot/test_eval.py` |

Not measured: live copilot accuracy and cost. That needs a billed run (`axiom.copilot.eval` with a provider
key and `AXIOM_COPILOT_EGRESS=on`), which the owner starts; record its numbers here when it happens.
