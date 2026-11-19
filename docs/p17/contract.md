# P17 contract — controlled IFC edits (first slice)

Frozen 2026-11-19 by Claude (lead). Changes need lead approval and a dated note here.

Amendment 2026-11-19 (freeze): Codex has a small token budget, so Claude implements stage A (writer) and
stage B (actions). Codex takes small bounded tasks: A-tests (the §2 known-answer tests, written first
against these signatures in `tests/test_edits_writer.py`), then a read-only review of the writer, then
stage C split into small pieces. Shared definitions stay rejected in this slice (owner deferred
copy-on-write).

## Outcome

A person or the copilot can **propose** one narrow edit to one element. Axiom previews and validates it
without touching any file. A person **approves** it explicitly. Axiom then writes a **new IFC file**
next to the untouched source, ingests it as a **new revision**, audits it and compares it with its base.
Undo is a new edit that writes another revision; history is never deleted.

First slice: two operations, one element each, IFC4 only.

Non-goals (deferred, named so they are not built by accident): geometry, placement, materials, spatial
moves, creating or deleting elements, creating property sets, type-level (IfcTypeObject) property edits,
batch edits over many elements, IFC2X3 / IFC4X3, quantity edits, copy-on-write of shared definitions,
merging concurrent proposals, identity/roles (P18), "rerun only affected checks" (the full audit reruns).

## 1. Operations (`axiom.edits.models`, pydantic, `extra="forbid"`)

```python
class SetProperty(BaseModel):
    op: Literal["set_property"]
    global_id: str                    # 22-char IFC GlobalId
    pset: str                         # existing occurrence property set on the element
    name: str                         # property name (existing, or new inside that pset)
    value: str | float | int | bool   # JSON scalar, StrictBool/StrictInt/StrictFloat/StrictStr
    ifc_type: Literal["IfcLabel", "IfcText", "IfcIdentifier", "IfcBoolean", "IfcInteger", "IfcReal"]
    expected: Scalar | None           # current value the proposer saw; None = property absent

class SetClassification(BaseModel):
    op: Literal["set_classification"]
    global_id: str
    system: str                       # IfcClassification.Name already present in the file
    identification: str
    name: str | None = None
    expected: str | None              # identification currently held in that system; None = none

Operation = Annotated[SetProperty | SetClassification, Field(discriminator="op")]
```

Rules checked by the writer (each failure is an `EditRejected(code, detail)`; codes are stable strings):

| code | when |
|---|---|
| `unsupported_schema` | file schema is not IFC4 |
| `target_not_found` | no IfcProduct with that GlobalId |
| `ambiguous_target` | more than one entity carries that GlobalId (fixture `duplicate_guid` W1/W2) |
| `pset_not_found` | the element has no occurrence pset of that name (read with `should_inherit=False`) |
| `shared_definition` | the pset, or the classification reference being replaced, is related to any other object; editing it would change that object too. Copy-on-write is deferred |
| `type_mismatch` | existing property's nominal value type differs from `ifc_type`, or `value` does not fit `ifc_type` (bool for IfcReal, non-finite float, …) |
| `system_not_found` | no IfcClassification with that Name |
| `stale_value` | the current value or identification differs from `expected` |
| `no_change` | the new value equals the current one |
| `unexpected_change` | post-write check (§2) found a difference outside the target |

Property values are typed from `ifc_type`, never guessed. Only `IfcPropertySingleValue` is in scope; any
other property kind on the target name is `type_mismatch`.

`set_classification` removes the element from its current reference in `system` with
`classification.remove_reference(reference, products=[element])`. Other products on that reference
keep it. The element is then linked to a reference in `system` with the same identification if one
exists, otherwise to a new one. If the old reference served only this element, the API's normal cleanup
applies. `shared_definition` applies only to set_property; a shared classification reference is safe
because the target is detached, not edited.

## 2. IFC writer (Codex, `axiom.edits.writer`, no database)

```python
@dataclass(frozen=True) class Change:   # one per operation
    global_id: str; step_id: int; field: str   # e.g. "property:Pset_WallCommon.FireRating", "classification:Uniclass 2015"
    before: Scalar | None; after: Scalar | None

@dataclass(frozen=True) class Preview:
    source_sha256: str; schema: str; changes: tuple[Change, ...]; digest: str   # sha256 of canonical JSON of (source_sha256, ops, changes)

class EditRejected(ValueError): code: str; detail: str

def preview(src: Path, ops: Sequence[Operation]) -> Preview                       # read-only; raises EditRejected
def apply(src: Path, dest: Path, ops: Sequence[Operation], *, stamp: Stamp) -> Preview
@dataclass(frozen=True) class Stamp: action_id: int; applied_at: datetime         # UTC
```

- `apply` never opens `src` for writing. It writes `dest` via a temp file and atomic rename, the
  same way `services.revisions.store_file` does.
- `apply` sets the STEP header `FILE_NAME.name = "axiom-action-<action_id>.ifc"` and
  `time_stamp = applied_at`. This makes the output deterministic for a given action, and different
  from every earlier file. An undo that restores old values must still produce a new revision; the
  `(model_id, file_sha256)` unique constraint would otherwise return the old revision.
- Post-write check: extract both files (`axiom.extract.extract`). Every element other than the target
  must be identical, and the target must differ only in the fields listed in `changes`. Otherwise
  delete `dest` and raise `unexpected_change`.
- `edit_pset(..., should_purge=False)`.
- One operation per call in the first slice (`len(ops) == 1`, else `ValueError`). The tuple shape
  stays so batches can come later without an API change.

Writer tests, `tests/test_edits_writer.py`, use synthetic fixtures from `tests/fixtures/factory.py`.
Tests come first. Known answers:

| case | fixture | op | expect |
|---|---|---|---|
| change existing value | `rev2` | W5 `Pset_WallCommon.FireRating` REI90→REI120, expected REI90 | one Change; re-extract shows REI120 |
| add missing property | `missing_props` | W1 FireRating = REI60 (IfcLabel), expected None | Change before None |
| stale | `rev2` | W5 expected REI60 | `stale_value` |
| no change | `rev2` | W5 → REI90 | `no_change` |
| type | `clean` | C1 `Pset_ColumnCommon.LoadBearing` → "yes" as IfcLabel | `type_mismatch` |
| duplicate | `duplicate_guid` | W1 | `ambiguous_target` |
| shared pset | built in the test: one pset related to two walls | `shared_definition` |
| classification | `clean` | C1 Uniclass 2015 Ss_20_10_75_35 → Ss_20_10_75_05 | C1 changes; every other column keeps its reference |
| unknown system | `clean` | system "OmniClass" | `system_not_found` |
| schema | IFC2X3 file built in the test | `unsupported_schema` |
| source intact | any apply | sha256(src) unchanged; dest sha differs; repeat apply with same Stamp gives identical bytes |
| survival | `rev2` apply | every non-target element equal before/after (the post-write check passes and is asserted directly) |

Run: `uv run pytest tests/test_edits_writer.py -q`.

## 3. Actions, approval and undo (Claude, service + persistence)

Migration `0015_edit_actions`: table `edit_actions`:

| column | meaning |
|---|---|
| id, model_id, created_at | |
| base_revision_id, base_file_sha256 | the revision the edit was proposed against |
| ops_json | operations as submitted |
| preview_json, preview_digest | output of `preview` at proposal time |
| proposed_by | `"user"` or `"copilot"` (free-text label, no identity until P18) |
| state | `proposed → approved → applied`, or `rejected` / `stale` / `failed` (terminal) |
| approved_at, applied_at | |
| result_revision_id, audit_run_id, comparison_id | filled on apply |
| undo_of | action id this one reverses, or null |
| error_code, error_detail | for `failed`, `stale` and writer rejections |

Service `axiom.services.edits`:

```python
def propose(engine, settings, model_id, ops, *, proposed_by) -> Action        # runs preview; EditRejected → 422, nothing stored
def approve(engine, action_id, *, preview_digest) -> Action                    # binds approval to exactly what was shown
def apply(engine, settings, action_id) -> Action                               # writer → ingest → audit → compare
def reject(engine, action_id) -> Action
def undo(engine, settings, action_id, *, proposed_by) -> Action                # proposes the inverse; needs its own approval
```

- **Stale.** Approve and apply both re-check that `base_revision_id` is still the model's latest
  revision and that its file sha matches. If not, the action becomes `stale` (409). Apply also re-runs
  `preview` and requires the same digest; a changed file is stale too.
- **Approval binds the preview digest.** The client must send back the digest it displayed. A mismatch
  returns 409 and the action is not approved.
- **Apply.**
  1. Write `files_dir/.edit-<action>.part`, then rename it into the content-addressed name.
  2. Run `revisions.ingest`, then `audits.run_audit` with the base revision's IDS and geometry options,
     then `comparisons.compare(base, result)`.
  3. Store the three ids.
  4. If any step fails, set the action to `failed` with the error. Files already written stay; nothing
     is deleted.
- **Undo.** The inverse is built from the applied action's `preview_json` (each Change's `before`).
  For set_classification with `before = None`, the inverse removes the reference. The inverse is
  proposed against the current head, so it goes stale if anything landed since. Undo creates a new
  action with `undo_of` set, and the original action row is never modified.
- **Source never written.** No code path opens a stored `<sha>.ifc` for writing. A test asserts
  every pre-existing file's bytes are unchanged after apply and after undo.

## 4. API, copilot and UI (Codex, after §3 merges)

- Routes under `/api/v1`:
  - `POST /models/{id}/edits` (propose)
  - `GET /models/{id}/edits`
  - `GET /edits/{id}`
  - `POST /edits/{id}/approve` with body `{preview_digest}`
  - `POST /edits/{id}/apply`
  - `POST /edits/{id}/reject`
  - `POST /edits/{id}/undo`
- Errors: 422 for `EditRejected`, carrying `code`. 409 for stale or a digest mismatch. 404 for an
  unknown id.
- Copilot tools: `propose_edit` and `preview_edit` only, with `proposed_by="copilot"`. There is no
  approve, apply or undo tool. A test asserts those names are absent from the tool list.
- Web:
  - an edit panel on the element view: before/after table, the preview digest, Approve, Apply;
  - a history list with undo;
  - en/ru/kk strings;
  - node:test coverage for the pure helpers;
  - one Playwright journey: propose → approve → apply → new revision visible → undo.

## 5. Ownership and order

| Stage | Owner | Branch / worktree | Files | Starts |
|---|---|---|---|---|
| A-tests | Codex | `agent/p17-codex-writer-tests`, `../axiom-bim-p17-writer-tests` | `tests/test_edits_writer.py`, `tests/fixtures/factory.py` (additive helpers only) | now |
| A writer | Claude | `agent/p17-claude-writer`, `../axiom-bim-p17-writer` | `src/axiom/edits/**` | now; merges with A-tests |
| B actions | Claude | `agent/p17-claude-actions`, `../axiom-bim-p17-actions` | migration 0015, `src/axiom/repo/edits.py`, `repo/tables.py` (new table only), `src/axiom/services/edits.py`, `tests/test_edits_service.py` | in parallel with A, against the §2 signatures; merges after A |
| C API/UI | Codex | `agent/p17-codex-api` | `src/axiom/api/**`, `src/axiom/copilot/**`, `apps/web/**`, `tests/test_api.py`, `tests/copilot/**`, e2e | after B merges |
| docs | Claude (lead) | main | `docs/p17/**`, `docs/DECISIONS.md`, `prompts/**` | |

## 6. Acceptance gate (from prompts/P17)

1. **Stale proposals reject.** Tests: a newer revision after propose blocks approve/apply with 409;
   `stale_value`; digest mismatch.
2. **Original bytes intact.** sha256 of every stored file is unchanged after apply and after undo.
3. **Unrelated elements survive the round-trip.** The writer's post-write check, plus a service test
   comparing the base and result snapshots on every non-target element.
4. **Change and undo evidence is complete.** Each applied action links base revision, result revision,
   audit run, comparison, preview digest and approval time. An undo links `undo_of`, and its result
   revision restores the before values (known-answer test).
5. **Agent cannot apply.** The copilot tool list has no approve/apply/undo; an API test shows a
   copilot-proposed action still needs approve with the digest.

## Open (owner)

- Shared definitions are rejected, not split. Real exports often share property sets; copy-on-write is
  the likely P17 follow-up and needs a decision on how the split is shown to the reviewer.
- IFC4 only. IFC2X3 support needs fixtures and a round-trip test before it is enabled.
