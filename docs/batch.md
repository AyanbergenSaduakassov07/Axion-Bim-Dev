# Batch IFC audit

```sh
axiom batch ./incoming --stage design --out ./results --project delivery
```

The command visits regular files directly in the folder in filename order, matching
`.ifc` case-insensitively. Use the same required `--stage` as `axiom audit`.
Use `unknown` for strict validation. Optional `--ids FILE` and `--geometry` apply
to every model. Each audit uses the configured Axiom database and file store,
the selected project (default `local`) and the filename stem as the model name.
Use a separate project to keep batch revisions apart from other audits.

Each file runs in its own process. A successful audit writes the standard audit
JSON plus the delivery gate, including its reasons. A processing failure writes
an error record with the worker exit code and the next file still runs. A rejected or undecided audit
retains its full report.

Read `summary.json` (an array) or `summary.csv` for the current run. Each row has
`file`, `decision` and `report` (relative to the output folder). Matching output
files are replaced. Report numbers follow the sorted input order. CSV prefixes
formula-like filenames with an apostrophe for spreadsheet safety. JSON preserves
the original filenames. Use a fresh folder to avoid keeping reports from earlier runs.

| Exit | Condition, in precedence order |
| --- | --- |
| 3 | Any processing error or no IFC files |
| 1 | Any gate returned `rejected` |
| 2 | Any gate returned `undecided` |
| 0 | Every gate returned `accepted` or `accepted_with_comments` |

CLI argument errors also exit 2 before a run starts. Check for a fresh summary
before consuming results. The gate assesses delivery information quality only.
