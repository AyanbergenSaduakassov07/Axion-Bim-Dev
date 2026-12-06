# P23 wave 6 contract — S3 ISO 19650 information container naming (frozen 2026-12-01)

Same rules as [wave 1](contract.md): one worktree per task, owned files only, known-answer tests, green CI (`uv run ruff check . && uv run ruff format --check . && uv run pytest -q`), lead merges.
Base: `main` at the commit that adds this file.

Why: ISO 19650-2 (adopted in Kazakhstan as СТ РК ISO 19650-2) requires each information container to carry a unique ID built from an agreed, documented convention of fields separated by a delimiter, plus status and revision metadata. The field codes themselves come from a national annex or the project's information standard, not from ISO 19650-2. Axiom therefore checks a model name against a **naming profile** that a project opts into. It never invents codes.

## T26 — container ID check against a naming profile (Codex; done by Claude, Codex out of quota)

Source for the only preset: CDBB, *National Annex guidance* (ISO 19650-2 NA guidance with the UK examples), https://www.cdbb.cam.ac.uk/files/national_annex_guidance.pdf — §1.1 field order and hyphen delimiter, Table 1.2 field lengths, §1.2.3–1.2.6 reserved and listed codes (Tables 1.3–1.5), Table 2.2 status codes and P/C revision format. Note in the profile that BS EN ISO 19650-2:2018 NA was revised in 2021 (field lengths no longer recommended, some status codes changed) and that text is paywalled, so the preset is `status: draft` and named after the guidance, not the NA.

Owns: `src/axiom/standards/naming.py` (new), `standards/iso19650/` (new: `uk-na-guidance.yaml` profile + `sources.yaml`), `standards/index.yaml` (one entry), `tests/test_naming.py` (new), one CLI subcommand in `src/axiom/cli.py`, one line in `run_audit` (`src/axiom/services/audits.py`), the scoring-config line for the new rule id.

1. A profile (YAML) lists: delimiter, ordered fields with min/max length and character class, and for each field either `codes` (a closed list, each with its source table) or `reserved` codes plus `open: true` (project-specific codes allowed). Optional `status_codes` and `revision_pattern`.
2. `check_container_id(name, profile)` returns one result per field (pass/fail with the field name, value and the source table), plus a result for the field count. Pure function, no I/O. The file extension is stripped first.
3. CLI: `uv run axiom naming NAME [--profile path]` prints a field-by-field table; exit 1 on a fail.
4. Audit: when the project's resolved packs include a naming profile, the model name is checked and fails become findings with rule id `ISO19650-NAME-001`, severity medium (warning), category `project_rule` is **not** used: the source is the profile's `sources.yaml`. A project without a naming profile gets `not_applicable`, never a pass.
5. Known answers from the guidance itself: `123456-ORG-A1-ZZ-M3-A-0001` passes (the guidance's own example uses `MO`, which is not in its type table: test that it fails on field 5 and say so in the test name); `NEWP-ABC-XX-ZZ-SP-S-0001` passes; a 6-field name, a 3-digit number, an unknown role letter and a wrong delimiter each fail on the right field.
6. No database migration, no API or web change in this task. Do not touch `src/axiom/rules/bsi*.py`.

## Open for the owner

- **Merged 2026-12-01.** `axiom naming NAME` checks any file name field by field; an audit checks the model name when the project's resolved packs include a naming profile (`ISO19650-NAME-001`, warning, never rejects). The profile hash is part of the pack hash, so certificates record it. Scoring 2026.12-4 maps `ISO19650-*` to model consistency (only projects that select the pack are affected).
- **Code lists are open.** Volume and level codes are reserved-only (projects add their own); type and role codes outside the guidance tables are warnings, as the guidance lets projects extend them. The guidance's own worked example (`…-MO-…`) uses a type code its table lacks: reported as a warning.
- **Not done.** Status and revision codes (Table 2.2) are not checked: Axiom has no container status metadata yet. bSDD classification check is the next S3 task.
- **Decide.** The preset is registered for jurisdiction GB, so a KZ project cannot pick it today (one jurisdiction per project). Kazakhstan has adopted ISO 19650-2 as СТ РК ISO 19650-2 but has no national annex codes that we hold. Options: (a) a project-level naming profile choice independent of jurisdiction, (b) a KZ profile once a customer EIR or Qportal convention is in hand.
