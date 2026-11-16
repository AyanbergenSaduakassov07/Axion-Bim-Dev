# P15 Known-Answer Integration Fixture Matrix

Purpose: Document P15 Task6 integration testing coverage.

Date: 2026-11-16
Task: P15 Task6 Integration Corpus
Test File: tests/test_evidence_pipeline.py

## Scenario Coverage

Tested scenarios and their results:

Clean IFC: Score 100, coverage 100, decision accept, no findings
Missing required property: Fail findings for expected elements, gate rejects
Missing prerequisite (no storeys): SPA-001 insufficient_data status
Duplicate GlobalId: GEO-002 fail findings, identity_unstable=true
Element identity stable: Same GlobalId across revisions despite material changes
Manifest hash stability: file_sha256 and ruleset_version stable on rerun
Certificate persists provenance: Payload contains decision, score, evidence_manifest_sha256
Certificate digest validates: valid=true on reread
Comparison detects findings: Events track new and resolved statuses
Report renders: findings list includes all discovery statuses
Fixture determinism: Findings equal on rerun, audit_run_id differs

## Service Contracts Tested

audits.run_audit(): Complete audit pipeline with findings, counts, reproducibility, MHI
gate.audit_gate(): Acceptance decision based on findings and policy
certificates.issue(): Frozen decision and evidence with digest validation
comparisons.compare(): Finding events and identity stability tracking
reports.build(): Assembled report with all metadata and findings

## Known Gaps

Malformed STEP and unsupported schema validation depend on Task 4 integration.
Validator timeout handling requires bounded adapter implementation.
BCF import fidelity requires external BIM application testing (Task 7).
Legacy audit rerun behavior depends on Task 1 database migrations.

## Test Execution

Command: uv run pytest tests/test_evidence_pipeline.py -v
Linting: uv run ruff check tests/test_evidence_pipeline.py
Format: uv run ruff format tests/test_evidence_pipeline.py

## Attestation

Manifest hashes are stable content identifiers, not cryptographic signatures.
Certificates freeze evidence at issue time; payload changes invalidate digest.
Identity keys remain stable across revisions for element tracking.
Comparison uncertainty signals lost evaluation, not defect resolution.
Complete evaluation is prerequisite to acceptance; score alone insufficient.
