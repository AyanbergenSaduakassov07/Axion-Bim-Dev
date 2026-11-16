# P15 Evidence-grade Audit Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans task by task. Codex and Claude use separate worktrees and explicit file ownership. Checkboxes describe future work; this document does not claim production implementation.

**Goal:** Make audit conclusions reproducible and conservative when required checks cannot run, then verify BCF interoperability and usability externally.

**Architecture:** Extend existing rule metadata and audit summary JSON with versioned provenance and explicit completeness. Preserve finding identities and historical certificates. Run a bounded conformance adapter locally inside supervised jobs.

**Tech Stack:** Python 3.12, FastAPI/Pydantic, SQLAlchemy Core/SQLite, IfcOpenShell 0.9.0.post1, IfcTester 0.9.0, React/TypeScript, bcf-client.

**Spec:** docs/AXION_ROADMAP.md R1; docs/AXIOM_TARGET_ARCHITECTURE.md; prompts/P15-evidence-audit.md.
**Baseline:** private main bc95a52; planning branch agent/p15-plan. Only this plan is owned by this task.

## Global constraints

- Axiom only; no Structra, shell integration, edits, structural solver or new YAML framework in P15.
- Local validation; no customer files sent to public services or LLMs.
- Keep all six existing statuses; add insufficient_data. Missing a mandated property remains fail. Missing a prerequisite to evaluate a different check is insufficient_data.
- MHI stays information quality. IFC conformance is not physical safety or comprehensive building-code compliance.
- Preserve identity_key and historical certificate payloads/hashes. A digest does not authenticate an issuer.
- Material logic gets known-answer checks first. No production changes are authorized by this planning task.
- No public push or external outreach. Outside-tool/user evidence can remain pending but cannot be replaced by a developer walkthrough.

## Review focus

1. An IDS file exists but its facets were not evaluated: score 100 cannot produce acceptance.
2. A prior defect disappears because evaluation lost inputs: comparison must be uncertain, not resolved.
3. Malformed/unsupported IFC fails before ingestion: retain a job/conformance artifact without manufacturing an audit pass.
4. Legacy summaries lack new fields: show unknown provenance and require rerun for a new evidence-grade conclusion; preserve existing certificates.
5. BCF opens but selects the wrong object or duplicates topics: external verification must test actual identity/viewpoint/reimport.

## Source evidence and coordination

Tier 2 graph evidence used original Axiom generation 2026-11-16T10:15:44Z. Private source at bc95a52 has no src/tests/apps/scripts changes from original 4742bb0. Graph symbols run_audit and Finding were traced inbound/outbound, then exact private source was read. Coverage on 29 material files recorded no gaps; this is best-effort, not proof of completeness. The HTML report template has recorded parser gaps and requires direct source reading.

Confirmed observations:
- findings.py has six statuses and a free-form evidence dictionary, without insufficient_data.
- rules/engine.py retains fail/warning/error findings; not_evaluated remains counts only. RuleMeta lacks source and required-input fields.
- ids/adapter.py already handles schema applicability/cardinality and not_evaluated states; reuse its conformance fixtures.
- services/audits.py freezes rule metadata/counts and reproducibility but not a complete canonical evidence manifest.
- score/mhi.py excludes not_evaluated/error from score while lowering coverage. Warning currently contributes to evaluated coverage.
- services/gate.py treats a non-null IDS hash as ids_checked. score/gate.py has no required-check completeness input.
- services/comparisons.py uses presence in counts as evaluation; a check that ran without evaluating an element can incorrectly permit a resolved event.
- certificates freeze decisions and use a digest, explicitly not a signature.
- services/reports.py enriches stored findings; BCF exports fail/warning only. Do not turn missing-input limitations into misleading physical-defect BCF topics.

Claude research branch agent/p15-audit-research is independently mapping checks/standards. Its committed findings must be reconciled before implementation approval. Do not edit Claude's research document.

## Task 1 — Rule provenance and stable manifest

**Files:** modify src/axiom/rules/engine.py, rules/builtin.py, ids/adapter.py, services/audits.py; create src/axiom/audit_evidence.py, tests/test_audit_evidence.py; extend tests/test_audit_service.py.

**Interfaces:** RuleSource(kind, reference, edition, clause, uri), with nullable edition/clause/uri and kind in ifc_spec/ids/project_rule/heuristic/unknown. RuleMeta gains source and required_inputs: tuple[str, ...], with explicit legacy defaults. build_manifest(snapshot_meta, output, scoring_config, dependencies) -> dict: schema_version=1, source SHA, IFC schema, full scoring config digest, engine/dependency versions, rule metadata and IDS hash. Record a build/source digest and lockfile hash where available; package version 0.1.0 alone is insufficient. Include opt-in QTO-002 code/version in the effective executed-rule digest. Keep timestamps outside the stable manifest hash.

- [ ] First test reordered dictionaries produce equal hash; changed rule/config content changes hash; changed rule implementation with reused version is detectable through code/build digest; unknown source stays unknown; identity_key stays unchanged. Include a developer rule-version baseline check with an explicit intentional-update procedure.
- [ ] Implement provenance and populate real sources for built-ins/IDS. GEO-003-style heuristics must not claim normative clauses.
- [ ] Store manifest in summary_json. Historical reads return explicit legacy/unknown fields, never current registry metadata masquerading as historical data.
- [ ] Run uv run pytest tests/test_audit_evidence.py tests/test_audit_service.py tests/test_rules.py tests/test_ids.py -q.
- [ ] Commit this contract independently.

**Gate:** Same input/config produces equal stable manifest; no invented clauses or reconstructed historical provenance.

## Task 2 — Missing inputs, stored evidence and scoring

**Files:** findings.py, rules/engine.py, rules/builtin.py, ids/adapter.py, score/mhi.py, repo/audits.py as required; tests/test_rules.py, test_ids.py, test_mhi.py, test_audit_service.py.

**Interfaces:** Add CheckStatus.INSUFFICIENT_DATA. Retain insufficient_data and not_evaluated explanations alongside current reportable outcomes, without storing one row per pass. rule_completeness(counts, required_rule_ids) -> dict: complete, unresolved_rule_ids, reasons, per-rule counts. Required set is frozen for the run: built-ins + submitted IDS; geometry only if requested. Missing/zero-evaluation rule or error/not_evaluated/insufficient_data makes the required run incomplete unless no applicability is explicitly established.

- [ ] Pin required-property absence as fail; absent computational prerequisite as insufficient_data; skipped check as not_evaluated; exception as error.
- [ ] Give zero-population rules an explicit applicability result. Do not accept an empty generator as proof of completion.
- [ ] Persist missing input names and reason codes; retain identity semantics.
- [ ] Add insufficient_data to the coverage denominator; retain pass/(pass+fail) score and current warning semantics.
- [ ] Round-trip statuses through persistence and legacy summary reads. Inspect actual tables/DB constraints before deciding no migration; add the next migration only if necessary.
- [ ] Run uv run pytest tests/test_rules.py tests/test_ids.py tests/test_ids_conformance.py tests/test_mhi.py tests/test_audit_service.py tests/test_migrations.py -q; commit.

**Known answer:** Four pass plus two insufficient_data gives score 100, coverage 66.6667%, incomplete=true. All not_applicable yields no scored population, not acceptance by default.

## Task 2a — Correct rule scope and usefulness claims

**Files:** rules/builtin.py, extract/extractor.py, extract/snapshot.py, repo/revisions.py, repo/tables.py and next migration if snapshot fields change; tests/fixtures/factory.py, test_extract.py, test_rules.py and new quantity-plausibility checks.

**Interfaces:** Preserve has_representation's existing meaning; add persisted representation_identifiers: tuple[str, ...] and a legacy unknown indicator if needed for Body-specific checks. Do not infer a Body from RepresentationType. Use Task 4's full-file schema validator for IfcRoot uniqueness; keep GEO-002 explicitly scoped to extracted elements unless expanded to all roots with adequate evidence. Any behavior-changing rule update bumps its version.

- [ ] Turn Claude's probes P1 (Axis-only wall), P2 (all-zero base quantities) and P5 (wall/storey duplicate GlobalId) into fresh synthetic regression cases, not edits to vendored CC BY-ND fixtures.
- [ ] GEO-001 must distinguish Body representation presence from shape tessellation validity. Check aggregate parts correctly; old snapshots lacking identifiers require re-extraction or insufficient_data, not an inferred pass.
- [ ] Preserve QTO-001 as an existence check with explicit UI wording. Add QTO-003 v1 as a separate heuristic: an eligible nondegenerate geometric element whose provided length/area/volume base quantities are all zero or negative gets warning with exact values/units; absent applicable values -> not_applicable; unknown geometry extent -> insufficient_data. Counts unrelated to dimensional quantities are excluded. Do not assert that every legitimate zero value is a code violation or invent an IFC normative rule.
- [ ] Prove P5 is caught by Task 4 while GEO-002 reports its true element-only scope. No whole-file uniqueness claim may rely on its current element index.
- [ ] Add direct SPA-002 duplicate-name and duplicate-elevation fixtures. Pin behavior of a missing unit assignment as unknown evidence; do not silently treat an IfcOpenShell default scale as proof of declared units.
- [ ] Test persistence/migration and legacy reads for new snapshot fields; run extraction, rules, audit, MHI and migration tests. Commit rule corrections independently.

**Gate:** Descriptions match demonstrated scope. Presence, usability and successful geometry evaluation remain separately labeled. Task 2a depends on Task 2; full-file uniqueness acceptance also depends on Task 4.

## Task 3 — Gate, certificate and comparison regressions

**Files:** score/gate.py, services/gate.py, services/certificates.py, services/comparisons.py, revision/regression.py; tests/test_gate.py, test_certificate.py, test_regression.py, test_comparison_service.py and test_cli.py.

**Interfaces:** decide gains keyword required_checks_complete: bool = False, completeness_reasons: tuple[str, ...] = (). Existing rejection conditions take precedence; otherwise incompleteness yields undecided. Legacy live gates return rerun-required for evidence-grade decisions. New certificates freeze manifest hash and completeness; old payloads stay unchanged. Comparison supplies genuinely complete rule IDs, not every key in counts.

- [ ] Regression first: score 100 + IDS hash + IDS not_evaluated -> undecided; required checker error -> undecided; waiver cannot waive absent evaluation. All IDS specs targeting another schema -> undecided even though their individual not_applicable results are legitimate. Track schema-compatible IDS presence separately from valid optional specs with zero matches; those optional cases must not incorrectly count as engine failure.
- [ ] Blocking known failure still rejects with incomplete peers; complete clean case still accepts.
- [ ] Failure -> insufficient_data/not_evaluated/error becomes uncertain; proven pass becomes resolved; preserve GlobalId/version-change protections.
- [ ] Old certificate hash remains valid after reads; new certificates contain evidence snapshot; changed payload breaks digest.
- [ ] Run targeted gate/certificate/regression/comparison/CLI checks; commit.

**Gate:** Presence of an IDS hash is never used as evidence that its checks completed.

## Task 4 — Bounded local IFC validation

**Files:** create docs/validation-adapter-decision.md, src/axiom/conformance.py, tests/test_conformance.py; integrate jobs/kinds.py and services/audits.py after the adapter decision.

**Interface:** validate_file(path: Path, *, timeout_s: float) -> ConformanceResult: adapter/version/schema, status completed/unsupported/error, assertions, resources, layers_checked/layers_not_checked. Assertions identify source reference, result and STEP ID/GlobalId when resolvable. Artifacts link to source SHA even if no revision could be ingested.

- [ ] Scratch spike: valid IFC, malformed STEP, EXPRESS violation, unsupported schema, timeout. Measure memory/time; record exact upstream revision and all submodule/dependency licenses.
- [ ] Verify current primary docs and Context7 before new APIs. Sources: https://github.com/buildingSMART/validate and https://docs.ifcopenshell.org/autoapi/ifcopenshell/validate/index.html.
- [ ] Start with the already-pinned IfcOpenShell schema validator and evaluate simple_spf in the same local worker. Benchmark express_rules=False and True independently before deciding claimed coverage. Evaluate buildingSMART Gherkin rules only as a pinned, optional subprocess with its own environment: research reports conflicting pins and Django coupling. Verify each license and fixture right; parent repository MIT metadata alone is insufficient.
- [ ] Normalize results, enforce worker limits and keep parse-failure evidence on the job before/without ingestion. No external IFC transmission.
- [ ] Link successful validation to manifest/completeness; errors make a required check incomplete; conformance failures prevent acceptance.
- [ ] Run conformance/job/upload/audit tests; commit decision and bounded integration.

**Gate:** Empty output is a pass only when the adapter confirms that the declared layers actually ran. Unsupported/crashed adapters never imply valid IFC.

## Task 5 — API, UI and report explanation

**Files:** api/schemas.py, api/routes.py, services/browse.py, services/reports.py, report/report.html.j2; apps/web/src/api/client.ts, pages/Quality.tsx, pages/Gate.tsx, ui.tsx, existing localization files; generated api/openapi.json and schema.d.ts; API/report/web tests.

**Interfaces:** Audit summary exposes evidence_manifest, required_checks_complete and completeness_reasons. Finding detail joins that audit's persisted provenance. Legacy fields are explicitly unknown. Display/filter all incomplete/error statuses; show the exact missing-input reason.

- [ ] Check new/legacy reports, model-level results, zero populations, every status and missing source references.
- [ ] Add web scenarios for provenance, insufficient_data, legacy rerun badge and undecided gate. Never derive safety from MHI.
- [ ] Run uv run python scripts/export_openapi.py; in apps/web run npm run gen:api; keep manually maintained RuleMeta/AuditSummary types aligned.
- [ ] Run relevant backend API/report checks, npm run typecheck, npm test and npm run build; use existing Playwright for critical finding/gate interaction.
- [ ] Commit public contract and presentation together.

**Gate:** Users can distinguish fail, not applicable, not checked, unavailable input and execution error in web and HTML report.

## Task 6 — Known-answer integration corpus

**Files:** tests/fixtures/factory.py, existing expected fixtures, tests/test_evidence_pipeline.py, docs/p15-fixture-matrix.md and targeted regression/job tests.

- [ ] Cover clean IFC, missing required property, absent prerequisite/storey, duplicate and regenerated GlobalIds, malformed STEP, unsupported schema, skipped optional geometry, validator timeout and legacy audit.
- [ ] Reuse licensed IDS pairs unchanged and write new synthetic mutations. The vendored IDS cases are CC BY-ND 4.0, so do not edit those files for derived regression cases. Record expected results/data licenses; do not commit customer models.
- [ ] Assert source/manifest hashes, rule source/version, counts/statuses, MHI/coverage, gate, comparison and certificate/report evidence.
- [ ] Repeated run with different clock yields equal content manifest hash; changed score config with reused display version changes it.
- [ ] Run uv run ruff check ., uv run ruff format --check ., uv run pytest -q; record representative public-model time/memory.
- [ ] Commit actual results. Historical baseline is 271 passed/1 xfailed; do not claim that as implementation verification. The historical intermittent migration-test issue remains unproven fixed.

## Task 7 — Actual BCF import

**Files:** docs/p15-bcf-verification.md, tests/test_bcf.py when needed; change report/bcf.py/services/reports.py only for observed defects.

- [ ] Owner chooses an accessible target BIM application/add-in. Record exact build and supported BCF versions.
- [ ] Export supported 2.1/3.0 from two revisions of synthetic IFC: known GlobalId/Tag, fail and warning, assignee, due date, issue history.
- [ ] In target tool inspect topic count, object selection, camera, units/coordinates, triage/history and repeated import behavior. Stable GUID is not proof of target deduplication.
- [ ] Record hashes and sanitized screenshots/evidence; private captures stay out of Git. If access is absent, leave the gate pending.
- [ ] Reproduce observed exporter defects as targeted checks before fixes, rerun export checks and reimport.
- [ ] Commit real outcomes, including unsupported cases and limitations.

**Gate:** At least one named target application demonstrates correct object selection and a useful viewpoint. XML/schema tests alone do not meet this gate. No inbound BCF sync in P15.

## Task 8 — Outside-user pilot and release decision

**Files:** docs/p15-pilot-protocol.md, docs/p15-release-results.md; separate defect tasks for production changes.

- [ ] Prepare a local/trusted 30–45 minute walkthrough: upload, IDS, evidence, incompleteness/MHI interpretation, comparison, certificate and BCF handoff.
- [ ] Ask the owner to arrange an outside BIM practitioner and data rights/consent; do not contact anyone without authorization.
- [ ] Reviewer uses independent public/authorized IFC plus known-answer cases. Record role/experience and observations without personal identifiers.
- [ ] Measure expected/observed issues, missed findings, false positives, ability to find source/element, correct interpretation of score versus completeness, BCF usability and task time.
- [ ] Reproduce material defects, add targeted checks and rerun affected scenarios.
- [ ] Integrator marks P15 done only after deterministic checks, real BCF and outside-user evidence. Pending external access keeps the gate open.
- [ ] Commit evidence and pass scoped next work to P16.

## Order, ownership and decisions

Task 1 → 2 sets contracts. Task 2a and Task 3 follow serially where their files overlap. Task 4 research can run concurrently; integration waits for 1–3. Task 5 waits for 2a, 3 and 4; Task 6 closes deterministic integration. Prepare Task 7 early; Task 8 uses integrated behavior. One owner per overlapping file; integrator merges serially. Each task ends in its own reviewable commit.

Owner decisions: first target BIM application/access; outside practitioner and model rights. No structural jurisdiction is required for this IFC-information stage. P16 will allow configured required-check subsets; P15 conservatively uses built-ins plus submitted IDS plus requested geometry. Upstream validator license/runtime suitability remains Task 4's go/no-go.

## Claude research reconciliation — completed

Read Claude commit cbb4341, docs/P15_EVIDENCE_AUDIT_RESEARCH.md, in /Users/ayanbergen/Desktop/Projects/axiom-bim-p15-audit-research. That is a worktree of the original repository, not the initially prepared private-clone research worktree. No changes or merge were made there. Integrator must import/cherry-pick this research commit into private main before implementation; its history base is 4742bb0 and its sole research document is non-overlapping.

- Agree with P3/P4: add all-wrong-schema IDS and 5%-coverage regression cases. Prefer explicit required-check completeness over Claude's proposed arbitrary min_coverage threshold: a high overall percentage can still conceal one critical unevaluated check. Configurable tolerances/subsets remain P16.
- Agree with P1/P5: Task 2a fixes Body-presence wording/behavior and delegates whole-file uniqueness to an explicit full-file validator.
- Qualify P2: zero quantities are suspicious but not universally invalid. Add a separately labeled heuristic instead of converting an existence check into a false normative failure.
- Resolve status vocabulary explicitly: add insufficient_data end-to-end while retaining fail for absent required properties and not_evaluated for deliberately skipped work.
- Add missing build/lock/dependency digests, opt-in QTO provenance and intentional rule-version check in Task 1.
- Adopt Claude's bounded-validator recommendation: existing local IfcOpenShell first; Gherkin only after an isolated pinned runtime/license spike. No full second web stack and no hosted upload.
- BCF import and outside reviewer remain genuinely external gates. Claude reports neither was run. Its suite/probe observations are research evidence, not new implementation test results.
