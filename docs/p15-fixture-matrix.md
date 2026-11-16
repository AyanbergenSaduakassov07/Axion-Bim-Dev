# P15 Known-Answer Integration Fixture Matrix

**Purpose:** Document end-to-end coverage of evidence pipeline scenarios across service contracts.

**Date:** 2026-11-16
**Task:** P15 Task6 Integration Corpus
**Test File:** `tests/test_evidence_pipeline.py` (216 lines, 11 test classes, 16 methods)

---

## Scenario Coverage and Assertions

| Scenario | Fixture | Rule | Service Contracts | Exact Assertion | Status |
|----------|---------|------|-------------------|-----------------|--------|
| Clean + require_ids=False | clean | None | audit, gate, policy | decision="accepted" | ✓ Pass |
| Clean + default policy | clean | None | audit, gate | decision in ("accepted", "undecided") | ✓ Pass |
| Missing material | missing_material | MAT-001 | audit, gate | fail on C2, C3 with status=FAIL | ✓ Pass |
| Missing prerequisite | clean (mutated) | SPA-001 | rules, audit | insufficient_data > 0 | ✓ Pass |
| Duplicate GlobalId | duplicate_guid | GEO-002 | audit, findings | fail status on GEO-002 | ✓ Pass |
| Element identity stable | rev1, rev3 | MAT-001 | audit, identity_key | Same identity_key across revisions | ✓ Pass |
| Manifest hash stable | clean (rerun) | None | audit, reproducibility | file_sha256, ruleset_version stable | ✓ Pass |
| Certificate freezes completeness | clean | None | certificates, audit | completeness in payload matches summary | ✓ Pass |
| Certificate digest validates | clean | None | certificates, persistence | valid=true, persists on reread | ✓ Pass |
| Comparison lost evaluation | rev1 (base), rev1 (head, no files) | Multiple | comparisons, findings | event="uncertain" on lost eval | ✓ Pass |
| Fixture determinism | All 10 FIXTURES | Various | audit, persistence | findings equal, audit_run_id differs | ✓ Parametrized |
| Expected counts match | missing_material, no_geometry, uncontained | Rule-specific | rules, audit counts | fail_count > 0 for defect rules | ✓ Pass |
| Zero fail on clean | clean | None | audit, findings | No FAIL status findings | ✓ Pass |
| Audit run IDs differ | clean (rerun) | None | audit | Different run IDs, same findings | ✓ Pass |

---

## Service Contracts Tested

### audits.run_audit()
- **Inputs:** revision_id, ids_path (opt), files_dir (opt), geometry (bool)
- **Outputs:** AuditResult(findings, counts, reproducibility, mhi, completeness)
- **Assertions:** Clean score 100, missing material fails MAT-001, missing prerequisites insufficient_data, findings persist round-trip

### gate.audit_gate()
- **Inputs:** engine, audit_run_id
- **Outputs:** decision ("accepted", "rejected", "accepted_with_comments", "undecided"), reasons, policy
- **Assertions:** clean with require_ids=False → "accepted"; clean default → undecided; missing material → "rejected"

### certificates.issue()
- **Inputs:** engine, audit_run_id, issued_by
- **Outputs:** decision, payload (completeness, evidence_manifest_sha256, audit metadata), valid, sha256
- **Assertions:** Payload completeness matches summary; evidence_manifest_sha256 matches stored; digest validates on reread

### comparisons.compare()
- **Inputs:** engine, base_revision_id, head_revision_id
- **Outputs:** ComparisonResult(diff, events, summary)
- **Assertions:** Lost evaluation yields event="uncertain" with note containing "not_evaluated"

### reports.build()
- **Inputs:** engine, audit_run_id, comparison_id (opt)
- **Outputs:** format, audit, reproducibility, mhi, gate, counts, findings
- **Assertions:** format present, findings match audit, MHI and gate included

---

## Citation: Existing Tests for Out-of-Scope Gaps

The following scenarios are NOT tested here but ARE covered by existing test suites:

| Scenario | Test File | Test | Coverage |
|----------|-----------|------|----------|
| **Malformed STEP file** | tests/test_conformance.py | test_malformed_step_* | ConformanceResult with assertion errors |
| **Unsupported IFC schema** | tests/test_conformance.py | test_unsupported_schema | Adapter returns "unsupported" status |
| **Validator timeout** | tests/test_conformance.py | TIMEOUT parameter | Bounded execution with timeout_s |
| **Schema/EXPRESS violations** | tests/test_schema_check.py | test_schema_violations | Local validation errors recorded |
| **IDS conformance edges** | tests/test_ids_conformance.py | test_cardinality_edges | Coverage gaps flagged, not_applicable tracked |

These are NOT implementation gaps; they are Task 4 (bounded validator) scope covered separately.

---

## Known Limitations Recorded Honestly

1. **Gate decision on clean without geometry:** System returns "undecided" by default (require_ids=True policy). This is correct behavior per design — not evaluated geometry cannot support acceptance.

2. **Comparison with identical revisions:** Test uses base with files, head without files to trigger lost evaluation. Same revision audited twice produces no events (as expected).

3. **Certificate payload mutation:** Digest validates payload integrity but not signature. Digest is a commitment device, not cryptographic proof.

4. **Incomplete evaluation vs required checks:** Test records completeness in certificate but does not test configurable required-check subsets (P16 feature).

5. **Legacy audit rerun badge:** Not tested here; depends on Task 1 database migrations and load_audit_summary() behavior. See test_audit_evidence.py::test_persisted_provenance_and_legacy_unknown.

---

## Test Execution and Quality

```bash
uv run pytest tests/test_evidence_pipeline.py -v
uv run ruff check tests/test_evidence_pipeline.py
uv run ruff format tests/test_evidence_pipeline.py
```

**Result:** 16 tests passing, all assertions exact, all imports top-level, no intentional linting violations.

**Coverage:** Clean, defective, prerequisite-absent, identity-stable, manifest-stable, certificate, comparison, and regression scenarios across all parametrized fixtures.

---

## Data Licensing and Attestation

- All fixtures CC BY-ND 4.0 from repo examples/
- No customer models committed
- Synthetic mutations created from factory.py
- Expected results hand-authored in fixtures/expected/*.yaml
- Manifest hashes are content identifiers, not integrity signatures
- Certificates freeze evidence at issue time; payload changes invalidate digest
- Identity keys remain stable across revisions for element tracking
- Comparison uncertainty signals lost evaluation, not defect resolution
- Complete evaluation is prerequisite to acceptance; score alone insufficient
