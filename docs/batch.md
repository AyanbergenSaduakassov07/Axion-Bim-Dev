# Batch IFC audit

```sh
axiom batch ./incoming --stage design --out ./results --project delivery
```

The command visits direct entries in filename order, matching extensions without
regard to case. It audits regular `.ifc` files. All IFC symlinks, directories named
like IFC files and unsupported `.ifczip` entries each produce an error row.
Both `batch` and `audit` apply the required `--stage` before running rules,
even when reusing a revision. The stage and audit results are saved together.
Use `unknown` for strict validation. Optional `--ids FILE` and `--geometry` apply
to every model. Each audit uses the configured Axiom database and file store,
the selected project (default `local`) and the filename stem as the model name.
Use a separate project to keep batch revisions apart from other audits.

Each worker has a time limit of `AXIOM_JOB_TIMEOUT_S` seconds (default 900).
Before copying the input to a private snapshot, the worker applies the job memory
limit (`AXIOM_JOB_MEM_MB`) where supported. Allow disk space for one extra IFC.
On timeout the command kills the worker process group and continues. Every report
includes the input filename in `file`. Completed audits retain the full audit JSON
and delivery gate, including rejected and undecided results. Error reports include
`reason` and `worker_exit` (null when no worker ran).

Read `summary.json` (an array) or `summary.csv` for the current run. Each row has
`file`, `decision` and `report` (relative to the output folder). Choose a new or empty output directory for the first run. Axiom marks it with
`.axiom-batch` and refuses nonempty directories without that marker. On reruns,
the command deletes both summaries and numbered reports such as `report-0001.json`
in the output folder. Use a dedicated folder. Report numbers follow sorted input
order. CSV prefixes formula-like filenames with an apostrophe and escapes characters
that UTF-8 cannot encode. JSON preserves the original filenames.

| Exit | Condition, in precedence order |
| --- | --- |
| 3 | Any processing error or no IFC files |
| 1 | Any gate returned `rejected` |
| 2 | Any gate returned `undecided` |
| 0 | Every gate returned `accepted` or `accepted_with_comments` |

CLI argument errors also exit 2 before a run starts. Check for a fresh summary
before consuming results. The gate assesses delivery information quality only.
