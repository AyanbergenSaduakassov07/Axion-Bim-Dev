# P23 wave 2 contract — provenance, packs, stage, georef (frozen 2026-11-30)

Same rules as [wave 1](contract.md): one worktree per task, owned files only, known-answer tests, green CI, lead merges.
Base: `main` after wave 1 (T3 changed gate/MHI; T4 the audit CLI; T1 quantities; T2 events).

## T5 — S0-b provenance surfaced (Claude)

`RuleSource` already carries kind, reference, edition, clause, uri (`rules/provenance.py`); the API exposes only
`source_kind` (`api/schemas.py:320`).

Owns: the finding row schema in `api/schemas.py`, `src/axiom/report/**`, `src/axiom/services/certificates.py`, `apps/web/src/pages/FindingsTable.tsx`.

Behaviour:

1. The finding API, the HTML/Markdown report and the BCF topic description show source kind, reference, edition and clause. Labels: IDS findings show the IDS file name and specification; Axiom rules are labelled "Axiom guidance".
2. From wave 1: persist the IDS version-mismatch reason (`ids_version_mismatch`, T4) in the audit summary and render it in the report; `MhiResult.blocked` / CLI "BLOCKED" stops counting advisory (`project_rule`/`heuristic`) criticals (T3 open question); show the MHI `partial` label in the web Quality page.
3. The certificate payload gains `sources`: a sorted, unique list of {kind, reference, edition, clause} over all evaluated rules, plus IDS file names and hashes. The digest covers it, and a known-answer test checks that changing a source changes the digest.

## T6 — S0-c pack resolver (Claude, after T5)

Owns:

- `standards/index.yaml` (new);
- the `src/axiom/standards/` package (new);
- the project settings for jurisdiction, object type and stage, which needs a migration;
- the API route plus the web picker on the IDS library page;
- tests.

Behaviour: a project selects jurisdiction and object type. The resolver returns the packs whose status is `draft` or `verified` for that jurisdiction, object type and stage, with `draft` clearly labelled. Audits evaluate the resolved packs as IDS, and the reproducibility record and certificate store `pack_id@version` and its hash. `tests/test_standard_packs.py` stays the gate for every pack.

## T7 — Q5 stage at upload (Codex)

Owns:

- `services/uploads.py`;
- the upload API schema;
- `apps/web/src/pages/Upload.tsx`;
- the CLI upload or audit `--stage` option;
- tests.

The web upload and CLI audit require users to choose concept, design, construction, handover, or unknown
(strict). The upload API requires the same choice in its multipart `stage` field.
The upload job stores the stage on the revision before auditing, including when an identical file reuses a
revision. Construction and handover use the existing `working` and `as_built` policy stages. Unknown clears
the stored stage, uses strict schema checks, and includes `stage_unset` in the gate reasons. Concept and design
retain the existing relaxed-stage rules in `score/gate.py`.

## T8 — Q9 georeference (Codex)

Owns: `extract/extractor.py` (georef part), `coordination.py` (`_georef*`), tests.

Behaviour:

1. IFC2X3 models read `ePSet_MapConversion` / `ePSet_ProjectedCRS` from IfcProject or IfcSite. This is the buildingSMART IFC2x3 georeferencing guidance; cite it in a comment.
2. Two map conversions are equal within 1 mm in eastings/northings/height and 1e-9 in axis and scale. These are named constants.
3. The CRS name is reported as is. A Kazakhstan CRS sanity list waits for a cited source (`pending_source`).

## T9 — S0-d landing labels (lead)

The Build/MCP, DWG→IFC and Twin pillars on `apps/landing` get a "roadmap" label in EN, RU and KK. The owner deploys.
