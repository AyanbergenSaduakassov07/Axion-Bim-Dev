# P15 BCF verification protocol

Status: preparation automated; external application import **pending**.

## Generate a review kit

From a repository checkout with locked development dependencies:

```bash
uv sync --frozen
uv run python -m scripts.bcf_verification_bundle /tmp/axiom-bcf-review-01
```

Use a new output directory. The generator refuses to overwrite existing content or write inside the repository. It only builds synthetic fixtures; it accepts no customer IFC, provider key, network destination or contact details. A temporary database is removed after generation. The fixture factory is part of this checkout, so this development tool is not a wheel-only CLI.

## Kit contents

- r1.ifc and r2.ifc: the same IFC4 test frame with stable element identifiers.
- r1/r2-bcf21.bcf and r1/r2-bcf30.bcf: actual Axiom export paths for BCF 2.1 and 3.0.
- r1/r2-report.json: stored audit evidence and triage used for those exports.
- manifest.json: exact file hashes, audit manifest hashes and expected topics/selectors.
- observations.json: a deliberately unfilled external-result record.

The expected outcomes are hand-specified in the generator and fail loudly if the audit no longer matches. MAT-001 on C2 persists, MAT-001 on C3 is fixed in r2, and CLS-001 on W1 remains a warning. C2 carries an in-progress state, synthetic reviewer, 2030-01-01 due date and changing notes/history. Every exported element has a synthetic authoring-tool ID. This tests transport of that field; it does not prove mapping to a native Revit element ID.

IFC identity and expected issues are stable. BCF archive bytes, export dates, history times and manifest hashes can differ across runs; use the exact hashes from the particular kit being reviewed. Reuse the same generated files for repeat-import tests.

## External application test

Owner dependency: select one available application/add-in and version that can load IFC and import the chosen BCF version. Record what it actually supports rather than assuming support from a product name. This protocol has not been run in a target application.

1. Copy the kit to the reviewer machine without uploading customer data. Record the manifest hashes, application, add-in, build, platform, BCF version, date and reviewer role.
2. Open r1.ifc. Import r1 BCF in a version the application supports. Expect exactly three topics: material C2, material C3 and classification W1.
3. Select each topic. Compare selected object name and GlobalId with manifest.json. Check a useful camera framing, model scale and coordinates. A screenshot of a topic list alone is insufficient evidence.
4. Inspect C2 assignment, status, due date, comment text, author and timestamps. Record unsupported fields individually.
5. Reimport the exact same r1 BCF. Record whether the application updates existing topics or creates duplicates. Stable exported topic GUIDs do not guarantee the target's behavior.
6. Load r2.ifc and import r2 BCF. C2 and W1 keep their topic GUIDs; C3 is absent from the second export. **Absence does not instruct the external application to close its old C3 topic.** Record retained/stale-topic behavior and any manual resolution needed.
7. If testing both BCF versions, use separate fresh target projects to avoid cross-version import contamination.
8. Update observations.json with pass/fail/unsupported for each check, concrete notes and sanitized evidence references. Preserve hashes of original artifacts. Keep captures outside Git unless explicitly approved for publication.

## Gate and failure handling

Require at least one named application's successful topic import, correct object selection and useful viewpoint, plus documented field/reimport behavior. Unsupported versions and fields are limitations, not silent passes. Missing target application or reviewer keeps this gate pending. Library round-trip/XSD tests do not fulfill it.

For a reproducible export defect, provide artifact hash, topic GUID, expected/actual behavior and tool version. Add a focused regression before editing report/bcf.py. Re-export and repeat the external check. This task does not add inbound BCF synchronization or promise native Revit round-trip support.

## Automated preparation evidence — 2026-11-16

The four kit tests cover both BCF versions, hand-specified topics, GlobalIds, synthetic authoring IDs, camera presence, triage/history, exact artifact hashes, pending external observations, overwrite refusal, repository-output refusal and failed-run cleanup. A CLI smoke run generated the synthetic bundle in scratch storage. These are automated library checks, not an external application result.
