# P15 implementation log

## Integration baseline

Claude research cbb4341 was imported as aeb97b6; Codex plan 3c802ce merged in f755e6c. Claude false-pass fix 131cc25 was imported as 370a058 after review. These changes exist only in private development. No public push was made.

## Task 1 — audit provenance

- Added immutable rule source/required-input declarations and a schema-versioned evidence manifest in audit summary JSON.
- Canonical content hash covers IFC hash/schema, executed rules (including opt-in QTO-002), complete scoring configuration, dependency versions, package source/config digest and available lockfile digest.
- Package source digest records actual installed Python/YAML content, not just package version or Git HEAD. Wheels without uv.lock explicitly record a null lock digest.
- Historical audit reads return evidence_manifest=null; no historical data or certificate payload is rewritten.
- Rule implementation baseline deliberately requires review when a rule function changes. For behavior changes bump its version and update the baseline. Helper/constants changes are additionally captured by the package source digest.
- Ruling: builtin declarations live in rules/provenance.py and are attached by the existing registry, keeping source metadata separate from Claude's active builtin.py fixes.
- Ruling: manifest is an additive stored artifact; existing finding identity, score semantics and certificate behavior remain for later P15 tasks.
- Known remaining policy differences: Claude's interim gate uses an 80% coverage floor; P15 Tasks 2–3 require explicit per-required-check completeness. Its all-zero base quantity fail is an Axiom policy, not an IFC/engineering-code conclusion; Task 2a revisits applicability and wording.

## Verification record

Initial new tests failed with missing axiom.audit_evidence, then passed after implementation. The integrated backend run passed 282 tests with 1 expected failure before adding the rule-version baseline. A migration test failed intermittently in an earlier full run, passed alone and in the later full run; no claim that its root cause is fixed.

Final verification and review results are recorded in the task handoff/commit report. This entry does not mark P15 complete: missing-input semantics, evidence-grade gate/comparison, bounded validator, BCF import and outside-user evidence remain open.

Fresh read-only review identified a scoring-order hash collision: first-match scoring patterns were sorted as JSON object keys. A failing overlapping-pattern regression reproduced it; manifest scoring rules now serialize as an ordered list. Web typecheck, 13 unit tests and production build passed. Build warnings concern optional Three.js exports used by ThatOpen; browser/3D end-to-end runtime was not checked. npm install reported two low-severity advisories; no forced dependency updates were applied.

Final backend verification: 284 passed, 1 expected failure; ruff lint and formatting clean. The reviewer verified the scoring-order correction. Task 1 is complete; P15 remains doing. Next owner should take Task 2 (missing-input states and completeness) from the integrated private main and coordinate overlapping rule/gate files with Claude.
