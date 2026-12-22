# COBie validation: external cross-check

Status (2026-12-22): **not run.** A validator was chosen, but this environment cannot execute it, so no third-party tool has checked Axiom's COBie output. Plan row 18 of `docs/p25/w62-ifc-engine-completion-plan.md` stays open until someone runs it on a machine with a JDK.

## Validator chosen

**USACE COBie QC Reporter**, GitHub `vdubya/CobieQcReporter` (GPL-3.0, last push 2020-04-16, Java 1.8 and Maven). Its README calls it a "standalone GUI tool for checking COBie Construction and Design files", started with `java -jar CobieQCReporter.jar`. It descends from the USACE ERDC / NIBS COBie Challenge Toolkit; the BIMserver COBie plugin release notes name a `CobieQCCommandLine` tool as the successor for QC reports at design or construction stage.

Why this one:
- It comes from the originators of COBie and checks design-stage and construction-stage requirements, not only the schema.
- It runs locally, so client IFC data never leaves the machine.

Alternatives not chosen:
- COBie Checker (cobiechecker.co.uk): web service taking `.xlsx` uploads, with stage breakdowns and a marked-up workbook. Closed source and needs an upload.
- BIM-Solutions/COBie-QA-checker: SharePoint Framework web part, "basic COBie 2.4 schema" checks only, needs a Microsoft 365 tenant.
- Solibri, Autodesk Model Checker: commercial and not scriptable here.

Sources (read 2026-12-22 from search excerpts and `gh api` on the repo; only the README and file list were read, not the QC source):
- https://github.com/vdubya/CobieQcReporter
- https://github.com/opensourceBIM/COBie-plugins/releases
- https://www.cobiechecker.co.uk/faq
- https://github.com/BIM-Solutions/COBie-QA-checker

## Why it could not run here

- No Java runtime (`java -version` finds none) and no Maven (`mvn` not found). The tool needs Java 8 and a local-jar Maven build (`pom.xml`, `install-jars-to-local-maven-repo.sh`, `lib/`).
- It is a GUI tool; headless use is not confirmed by the README.
- Installing a JDK and building a 2020 GPL project was out of scope for a docs-only task.

## What was done instead

Generated the input so the run is one step later.

- Model: `demo/real/pilot-models/infra43/Building-Architecture.ifc` (142 KB; local corpus, gitignored).
- Call: `export_cobie(path, format="xlsx")` from `src/axiom/report/cobie.py`.
- Output: 23 114 bytes. Row counts: Facility 1, Floor 1, Space 2, Zone 2, Type 15, Component 12; Contact, System, Document, Attribute, Coordinate and the other sheets 0. `PickLists` and `Summary` (20 rows) are Axiom additions.
- Axiom's own QC (`qc_failures`): 269 failures, mostly missing required cells (Type 196, Component 59) and the empty Contact sheet. This is Axiom's self-assessment, not an external result.

To finish the cross-check:
1. Install JDK 8+ and Maven, then build the repo per its README.
2. Regenerate the workbook with the call above.
3. Open it in the QC Reporter, run the Design stage and the Construction stage, and save the reports.
4. Compare its per-sheet error counts with the workbook's `Summary` sheet and add them to the Result table.

## Expected discrepancies (hypotheses, unverified)

- Axiom counts required cells, empty required sheets, duplicate names and broken references. The USACE QC also applies stage-specific rules and pick-list checks, so its counts will probably be higher.
- Axiom writes `n/a` for missing values (`MISSING` in `report/cobie.py`); the QC Reporter may not accept it as filled.
- The extra `PickLists` and `Summary` sheets may trigger warnings.
- Axiom follows COBie 2.4 (NBIMS-US V3); the QC Reporter's lineage is older (script name `cobie-2.0.1`), so sheet and column expectations may differ.

## Result

| Validator | Ran | Findings |
|---|---|---|
| USACE COBie QC Reporter | no (no JRE, no Maven) | none |
