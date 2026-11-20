# P17 contract — controlled IFC edits (first slice)

Frozen 2026-11-19 by Claude (lead). Changes need lead approval and a dated note here.

Amendment 2026-11-19 (freeze, lead): a Codex writer worker started by the previous coordinator was
already implementing the writer against an earlier scratch draft. Its interface is adopted as §1–§2 (STEP-id
selector, bytes in/out, copy-on-write of shared definitions) instead of restarting. Claude owns §3; Codex
gets small follow-ups (review, API/UI pieces). Undo restores the undone action's base content instead of
inverting operations (§3), so no remove-property operation is needed.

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

## 1–2. Operations and IFC writer (Codex, `axiom.edit`, no database)

A dependency-free kernel module: given **source IFC bytes** and a typed operation, it checks the
precondition, computes the before/after of the single targeted field, and returns **new bytes**. No
database, no revision, no files_dir, no routes, no migration.

```python
# src/axiom/edit/operations.py  — pydantic, frozen, extra="forbid"
class SetProperty(_Op):
    kind: Literal["set_property"]
    step_id: int                       # the one target element (el.id())
    global_id: str                     # must equal the element's GlobalId (PreconditionError otherwise)
    pset: str                          # e.g. "Pset_ColumnCommon"
    name: str                          # e.g. "FireRating"
    value: str | float                 # new NominalValue (bool/enum deferred)
    expected: str | float | None       # precondition: current value; None = currently absent/unset

class SetClassification(_Op):
    kind: Literal["set_classification"]
    step_id: int
    global_id: str
    system: str                        # IfcClassification.Name, e.g. "Uniclass 2015"
    identification: str                # IfcClassificationReference.Identification
    name: str | None = None
    expected_identification: str | None  # precondition on the existing ref in `system`; None = none yet

Operation = SetProperty | SetClassification   # discriminated on `kind`
```

```python
# src/axiom/edit/writer.py
@dataclass(frozen=True)
class FieldDiff:
    step_id: int; global_id: str
    path: str                 # "property:Pset_ColumnCommon.FireRating" | "classification:Uniclass 2015"
    before: Scalar; after: Scalar     # Scalar from axiom.extract.snapshot

@dataclass(frozen=True)
class EditResult:
    new_bytes: bytes; diff: FieldDiff; schema_name: str

class PreconditionError(ValueError): ...   # element absent, or expected value != current value
class UnsupportedEdit(ValueError): ...      # non-IFC4, or shape the first slice does not support

def preview(source: bytes, op: Operation) -> FieldDiff: ...
def apply(source: bytes, op: Operation) -> EditResult: ...
```

Rules the writer enforces (these are the contract, and each has a test in §4):

1. **Load from bytes, never mutate the input.** `ifcopenshell.file.from_string(source.decode())`; serialise
   with `.to_string().encode()`. `source` is returned to the caller unchanged; the writer is pure.
2. **IFC4 only.** `f.schema != "IFC4"` → `UnsupportedEdit`.
3. **Exact target.** `f.by_id(op.step_id)`; if absent or not an `IfcElement` → `PreconditionError`.
   Because the selector is the STEP id, duplicate GlobalIds select exactly one element.
4. **Precondition.** Read the current value through the *same* accessor the extractor uses
   (`ifcopenshell.util.element.get_psets` for property; `util.classification.get_references` for
   classification). If it differs from `expected` → `PreconditionError` naming both values. (`expected`
   is value-level; revision/hash-level staleness is checked in the service slice, §5.)
5. **Element-scoped mutation only — copy-on-write for shared definitions.** If the target Pset or
   classification reference instance is shared (referenced by more than one element via its
   `IfcRelDefinesByProperties` / `IfcRelAssociatesClassification` inverse), the writer creates a dedicated
   definition for the target so **unrelated elements are byte-for-byte unchanged** after round-trip. Use
   the authoring APIs the factory already uses (`ifcopenshell.api.pset`, `ifcopenshell.api.classification`).
6. **One field changes.** `extract(apply(source))` equals `extract(source)` except the one targeted field.

### Writer acceptance (Codex, known-answer, no DB, no provider calls)

Written RED first (all fail with `ModuleNotFoundError: axiom.edit`), then GREEN. Fixtures come from
`tests/fixtures/factory.build()` (synthetic, deterministic; no customer data). Command:

```
uv run pytest tests/test_edit_writer.py -q
```

| Test | Asserts |
|---|---|
| `test_set_property_changes_only_target` | set `Pset_ColumnCommon.FireRating="REI 120"` on C1; re-extract: C1 changed, C2/C3/C4 identical; `source` arg unchanged |
| `test_set_property_precondition_mismatch_rejected` | `expected` ≠ current → `PreconditionError` naming both |
| `test_set_property_absent_precondition` | `expected=None` sets a new value; `expected="x"` on an absent prop → `PreconditionError` |
| `test_shared_pset_copy_on_write` | two elements share one Pset; edit one; sibling byte-unchanged after round-trip |
| `test_duplicate_guid_selected_by_step_id` | `duplicate_guid` fixture (W1/W2 share GUID): edit by W2's `step_id`; W1 unchanged |
| `test_set_classification_adds_and_replaces` | add ref when none; replace when `expected_identification` matches; mismatch → `PreconditionError` |
| `test_non_ifc4_rejected` | IFC2X3 byte input → `UnsupportedEdit` |
| `test_roundtrip_preserves_unrelated_elements` | `extract(apply(src))` == `extract(src)` except the one field (full element-tuple compare) |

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
def propose(engine, settings, model_id, ops, *, proposed_by) -> Action        # runs preview; PreconditionError or UnsupportedEdit → 422, nothing stored
def approve(engine, action_id, *, preview_digest) -> Action                    # binds approval to exactly what was shown
def apply(engine, settings, action_id) -> Action                               # writer → ingest → audit → compare
def reject(engine, action_id) -> Action
def undo(engine, settings, action_id, *, proposed_by) -> Action                # preview = undone changes with before/after swapped; needs its own approval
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
- **Header stamp.** Before ingest the service sets STEP `FILE_NAME.name = "axiom-action-<id>.ifc"` and
  `time_stamp = applied_at` on the writer output, so every applied action yields new bytes and a new
  revision; the `(model_id, file_sha256)` dedup can never return an older revision for an edit.
- **Undo.** Allowed only while the undone action's result revision is still the model head (else
  `stale`, 409). The undo action's output is the undone action's **base revision bytes**, header-stamped
  with the undo action's id, ingested as a new revision, audited and compared. This restores additions
  and replacements exactly without a removal operation. Undo is its own action (`undo_of` set), needs its
  own approval bound to its preview digest, and the original row is never modified.
- **Source never written.** No code path opens a stored `<sha>.ifc` for writing. A test asserts
  every pre-existing file's bytes are unchanged after apply and after undo.

## 4. API, copilot and UI (OpenCode tasks O1–O4, after §3 merges)

- Routes under `/api/v1`:
  - `POST /models/{id}/edits` (propose)
  - `GET /models/{id}/edits`
  - `GET /edits/{id}`
  - `POST /edits/{id}/approve` with body `{preview_digest}`
  - `POST /edits/{id}/apply`
  - `POST /edits/{id}/reject`
  - `POST /edits/{id}/undo`
- Errors: 422 for `PreconditionError` / `UnsupportedEdit` (code `edit_precondition` / `edit_unsupported`). 409 for stale or a digest mismatch. 404 for an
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
| A writer | Codex → Claude | merged `e0992b8`, GlobalId check `9f1b2a1` | `src/axiom/edit/**`, `tests/test_edit_writer.py` | done |
| B actions | Claude | merged `ab77d42`, race fix `c3d684a` | migration 0015, `src/axiom/repo/edits.py`, `repo/tables.py` (new table only), `src/axiom/services/edits.py`, `tests/test_edits_service.py` | done |
| O1 web helpers | Codex | merged `6341fea` | `apps/web/src/edits/**`, `i18n-ru.ts`, `i18n-kk.ts` | done |
| O2 API routes | Codex | merged `4de4e98` | `src/axiom/api/edits.py`, one `include_router` line in `api/app.py`, `tests/test_api_edits.py` | done |
| O3 copilot tools | Codex | merged `da2e500` | `src/axiom/copilot/**`, `tests/copilot/**` | done |
| O4 edit panel UI | Claude | `813a75d` | `apps/web/src/edits/**`, element view hook-in | done |
| e2e, review, integration | Claude (lead) | main | Playwright journey, merges | after O4 |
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

### Gate evidence (2026-11-20, private main)

| # | Evidence |
|---|---|
| 1 | `tests/test_edits_service.py`: `test_newer_revision_makes_proposal_stale`, `test_approved_proposal_goes_stale_before_apply`, `test_stale_value_is_rejected_without_a_row`, `test_approval_binds_digest_and_apply_needs_approval`, concurrent/double apply; `tests/test_api_edits.py::test_new_revision_makes_approved_edit_stale` (409) |
| 2 | `test_apply_writes_new_revision_and_keeps_source`, `test_undo_restores_values_as_new_revision`: stored-file hashes unchanged |
| 3 | same two tests: every non-target element snapshot equals the base |
| 4 | same two tests: base/result revision, audit run, comparison, digest, approval time, `undo_of`; undo restores REI90 |
| 5 | `tests/copilot/test_edit_tools.py::test_only_preview_and_propose_are_exposed_as_edit_tools`, `test_propose_edit_requires_human_approval_with_its_digest` |
| UI | `apps/web/e2e/edits.spec.ts`: propose → approve → apply → revision 2 link → undo → approve → apply → revision 3 has REI90 |

Runs: `uv run pytest -q` 552 passed, 1 xfailed; Playwright 8/8; web unit tests 30/30; ruff clean.

## Open (owner)

- IFC4 only. IFC2X3 support needs fixtures and a round-trip test before it is enabled.
- Value types string and number; boolean/enumerated values deferred.

Amendment 2026-11-19 (lead): Codex stopped (token budget). Its §4 work is split into small OpenCode tasks
(§5). Apply now guards the expected head inside the revision-insert transaction (`after_seq`, backed by
`UNIQUE(model_id, seq)`), and every action state transition is conditional, after a Codex probe showed a
stale apply could land as a third revision. Regression: `tests/test_edits_service.py` concurrent/double apply.

Amendment 2026-11-20 (lead): Codex returned as the worker and did O1–O3. Claude did O4 and the e2e journey.
`EditActionOut.state` is a Literal, so the web uses the generated `EditActionOut`/`SetProperty` types. Copilot
element tools now return the STEP id so `propose_edit` can target an element. Migration 0016 (Codex) names
the two revisions UNIQUE constraints distinctly; they shared one name, which made the migration test flaky.
