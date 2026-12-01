# Standards packs

Requirement packs Axiom checks against, kept apart from Axiom's own rules. A pack is IDS 1.0 files plus a
`sources.yaml` that names, for every specification, the published standard that defines each class and property
and who makes the requirement binding. `tests/test_standard_packs.py` refuses a pack that misses either.

| Pack | Status | What it is |
|---|---|---|
| `kz/itz-template-buildings.ids` | draft 0.2 | Base LOI for buildings from СП РК 1.02-114-2018 п. 7.7, Прил. Е табл. Е.1 (architecture) and Е.2 (structure): 14 specs, each cited to its table item in `kz/sources.yaml`; only attributes with a single IFC equivalent. The customer adopts or edits it (Gosexpertiza: the customer sets the information content). Not yet mapped to СП РК 1.02-114 Прил. Е, whose text is paywalled. |
| `iso19650/uk-na-guidance.yaml` | draft 0.1 | ISO 19650-2 §5.1.7 container ID profile with the CDBB National Annex guidance codes (UK examples). Checks the model name (`ISO19650-NAME-001`, warning) when a project selects GB; `uv run axiom naming NAME` checks any file name. |

Rule: nothing becomes `verified` without the official text in hand and a clause number in `sources.yaml`.
Use: `uv run axiom audit model.ifc --stage design --ids standards/kz/itz-template-buildings.ids`, or add the file to a project's
IDS library. Plan: [docs/standards/plan.md](../docs/standards/plan.md).
