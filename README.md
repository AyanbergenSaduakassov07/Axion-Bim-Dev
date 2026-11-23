# Axiom BIM

[![CI](https://github.com/AyanbergenSaduakassov07/Axion-Bim/actions/workflows/ci.yml/badge.svg)](https://github.com/AyanbergenSaduakassov07/Axion-Bim/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
![TypeScript](https://img.shields.io/badge/TypeScript-React-3178C6)

**Quality control for building information models.** Axiom checks an IFC model against the client's requirements,
says whether a delivery can be accepted, shows what changed since the last revision, and points to every
problem element in 3D. Each result comes with its evidence.

On a real buildingSMART revision pair it catches the architect's fix: 42 of 47 walls gained the required
`FireRating`. The health index rises from 81.1 to 96.9, and it names the five walls still missing it.

![Quality Center: a wall without FireRating highlighted in the 3D model](docs/images/real-quality.png)

## Why

On a construction project, design firms hand over IFC models at every stage. Someone on the receiving side has
to check them before the models feed quantities, coordination and drawings. Today that check is mostly manual,
or it runs in desktop tools that cost thousands per seat. Axiom does it in a browser or from a CI job and gives
reproducible answers:

- **Can we accept this delivery?** Accepted, accepted with comments, rejected, or *not decided* when a
  required check could not reach a verdict, under a per-project and per-stage policy. The decision can be frozen
  as a certificate that hashes the file, ruleset, IDS and the audit's evidence manifest.
- **What is wrong, exactly?** Every finding carries the element's GlobalId, the rule id and version, the
  expected and actual values, and the evidence.
- **What changed since last time?** Elements are matched across revisions by GlobalId. Each finding is tracked
  as `new`, `resolved`, `persistent`, `recurring`, `changed` or `uncertain`.

Axiom measures *information quality*. It does not assess structural safety, and it never claims to.

## Tested on real models

**Enterprise and landmark run (2026-11-21):** 23 real IFC revisions in 6 projects, 0.3–65 MB, IFC2X3, IFC4
and IFC4X3. The set includes the Schependomlaan housing project (design model, 4D weeks and five subcontractors),
the US Army ERDC clinic, the Autodesk Revit samples, TU Wien, KIT and the 28 km Chesapeake Bay Bridge-Tunnel.
Every capability ran on every revision: 758 API steps, 0 failures. A 65 MB model is audited in 30 s; a
6-model clash run finds 12,242 hits in 112 s. The run found **5 defects in Axiom**, all fixed with regression
tests. Results: [RESULTS-enterprise](benchmarks/RESULTS-enterprise.md). Expert critique, with what still blocks
real use: [assessment](docs/assessment/2026-11-21-real-models.md).

Earlier runs on 15 public sample models (2–49 MB) took 0.9–24.5 s per model with peak memory under 2.7 GB:
[heavy models](benchmarks/RESULTS-heavy.md) and [popular samples](benchmarks/RESULTS-popular.md).

![Schependomlaan design model, week 37, in the 3D viewer](docs/images/real-schependomlaan-3d.png)

A [civil-engineer walkthrough](docs/user-test.md) of the web app on the Revit ARC/STR samples found real defects
*in the models*:
- Revit wrote wall volumes twice, once in mm³ under a declared m³ unit: off by 10⁹.
- The architectural and structural models' IfcSite reference locations are 25.85 km apart. The earlier
  figure came from the fractional-arcsecond parsing bug fixed in C5.

It also found three bugs *in Axiom*, fixed the same day ([D-49](docs/DECISIONS.md)).

| | |
|---|---|
| ![Revision comparison r1 → r2](docs/images/real-revisions.png) | ![Project coordination across disciplines](docs/images/real-coordination.png) |
| Revision comparison: 42 findings resolved, MHI +15.8 | Coordination: units agree, georeferencing does not |

## Features

| Area | What it does |
|---|---|
| **Extraction** | Elements, property sets, materials, classifications, quantities, units and spatial structure into versioned revision snapshots |
| **Validation** | IFC schema and EXPRESS rule conformance (IfcOpenShell validator, time- and memory-bounded), IDS 1.0 via IfcTester, and 11 deterministic rules: naming, materials, classification, spatial containment, unique storey names and elevations, 3D body geometry by representation identifier, placement outliers, plausible base and declared quantities, and declared vs geometric volume. Each rule records its source (IFC spec, IDS or project policy) and the inputs it needs |
| **Evidence-grade audits** | A missing input is `insufficient_data` with the exact missing item, never a pass or a fail. Every audit freezes which required rules reached a verdict and a hashed evidence manifest (file, rules, config, validator layers). Legacy audits without this record are flagged for a rerun |
| **Scoring** | Model Health Index (MHI) over seven weighted dimensions, with a versioned config. Unevaluated checks lower coverage, never the score ([formula](docs/PLAN.md)) |
| **Delivery gate** | Per-project, per-stage policy (concept → as-built) and a hash-frozen certificate. A perfect score with an unresolved required check stays *not decided*; waivers cannot waive a check that never ran. `axiom audit --gate` fails a CI job unless the delivery is accepted |
| **Revisions** | GlobalId diff, finding event history, MHI waterfall, recurring-issue detection. A finding whose check lost its inputs in the new revision is `uncertain`, not `resolved` |
| **Issues** | State, assignee, due date, notes, waivers, full change history, Markdown digest per assignee |
| **Exchange** | BCF 3.0 and 2.1 export with stable topic GUIDs and issue history as comments. Each viewpoint carries the GlobalId and the Revit ElementId, so issues open on the element in Revit add-ins, Autodesk Construction Cloud, BIMcollab and Solibri ([Revit workflow](docs/revit.md)). Printable HTML reports and CSV quantities |
| **3D viewer** | Browser viewer (ThatOpen / web-ifc): a click on a finding focuses the element, findings can be coloured, models are cached locally. Mac trackpad: pinch walks toward the cursor into rooms, two-finger scroll pans; keyboard and on-screen controls for orbit, pan and zoom |
| **Clash detection** | Hard clashes (depth over tolerance) and clearance checks between the latest model of each discipline, with IfcOpenShell's BVH tree in world metres. Results export as BCF. Shapes that cannot be processed are skipped and logged, not fatal |
| **Controlled edits** | Typed property and classification edits: preview, approval, a new IFC revision with the original hash kept, diff and undo |
| **Beam check** (bounded) | One simply supported beam under UDL (`ss-udl-v1`): span from the IFC Axis or Body, deflection and moment from user-given E, I and loads. Always labelled "Not for design"; missing inputs give `insufficient_data` |
| **Concept authoring** | A structured brief produces a one-storey IFC4 concept model that enters the normal audit loop, labelled concept-only |
| **Team access** | Bearer-token auth with viewer, editor and owner roles; non-members get 404. Backup, restore and upload quotas |
| **Coordination** | Latest delivery of every discipline side by side: units, georeferencing, storey levels |
| **Languages** | Web app, reports and finding messages in English, Russian and Kazakh |
| **Copilot** (optional) | Read-only assistant in English, Russian and Kazakh. It answers through tools over stored results, and a post-check strips every element id it did not see in a tool result |

## Architecture

```mermaid
flowchart LR
  subgraph Clients
    W[React + TS web app<br/>3D viewer]
    C[CLI / CI gate]
  end
  W -- REST / OpenAPI --> A[FastAPI routes]
  C --> S
  A --> S[Services]
  S --> R[Repositories<br/>SQLAlchemy Core]
  R --> D[(SQLite + content-addressed files)]
  A -- enqueue --> J[Supervised job runner<br/>subprocess, time + memory limits]
  J --> P[extract → rules + IDS → MHI → diff]
  P --> R
  S --> L[Copilot: tool loop<br/>+ citation check]
```

Design rules the code enforces ([all decisions](docs/DECISIONS.md)):
- **The backend is the source of truth.** The viewer renders and the LLM explains; neither computes an
  engineering result.
- **Strict layering.** Routes → services → repositories; routes never touch the database, and the CLI uses
  the same services.
- **IFC never runs inside a request.** Parsing and geometry run in subprocesses with time and memory limits,
  so a malformed 50 MB file cannot take down the API.
- **No false passes.** Statuses are `pass | fail | warning | not_applicable | not_evaluated | insufficient_data |
  error`, shown apart in the API, web app and reports. A check that could not run is never reported as passed,
  and the score's coverage says how much of the model was actually checked.
- **Reproducible findings.** Identity keys are stable across revisions, and every finding records the rule
  version and config it was produced with.

## Repository layout

```
src/axiom/      backend: api/ → services/ → repo/; extract, rules, ids, score, revision, report, jobs, copilot
apps/web/       React + TypeScript web app, 3D viewer, Playwright e2e
tests/          pytest suite; fixtures/ holds generated IFCs with golden expected.yaml
benchmarks/     load/check timings on public models (results in RESULTS*.md)
examples/       sample IDS requirements and model sources
scripts/        OpenAPI export, e2e seeding, BCF verification bundle
docs/           roadmap, architecture, ADR log, limitations, protocols (index: docs/README.md)
prompts/        execution queue for upcoming stages
```

## Engineering quality

- **Tests:** 416 passing backend tests (pytest) on generated IFC fixtures with golden `expected.yaml` results,
  including a known-answer corpus for every evidence state ([fixture matrix](docs/p15/fixture-matrix.md)), plus
  unit tests and Playwright end-to-end tests for the web app. CI runs both on every push.
- **Copilot safety:** a live evaluation suite (`axiom.copilot.eval`), prompt-injection fixtures and a citation
  post-check. Model output never reaches the database.
- **Security review:** Host allowlist (DNS rebinding), Origin check on writes, XML entity expansion blocked in
  IDS, a strict CSP, non-root containers, and rate limits on the copilot ([release check](docs/release-check.md)).
- **Tooling:** uv, ruff, Alembic migrations, typed OpenAPI client generated for the frontend.

## Quickstart

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22+.

```bash
uv sync
uv run axiom serve --port 8000            # API + job runner; data in ./data (AXIOM_DATA_DIR to change)
cd apps/web && npm ci && npm run dev      # http://localhost:5173
```

Or with Docker: `docker compose up --build`, then open http://localhost:3000.

### Demo

Fastest path: `bun run dev` from the repo root starts the API and the web UI and opens the browser. It uses
the real-model demo database in `demo/real/` when present. Ctrl+C stops both.

The local `demo/` folder (gitignored, not part of the repository) holds the sample models and a database
preloaded with the walkthrough project:

```bash
AXIOM_DATA_DIR=demo/data uv run axiom serve --port 8000
cd apps/web && npm run dev                # open "Office Building – Revit sample"
```

The models in `demo/models/` can be uploaded live. The best story is `Ifc4_Revit_ARC.ifc`, then
`Ifc4_Revit_ARC_FireRatingAdded.ifc` as revision 2, with `examples/ids/structural-basic.ids`. Without the
folder, `uv run python scripts/e2e_fixtures.py /tmp/axiom-models` generates a small deterministic set. The
[demo script](docs/demo-script.md) walks through it.

The real-model demo lives in `demo/real/` (also gitignored): a database preloaded with the 6 enterprise projects
of [RESULTS-enterprise](benchmarks/RESULTS-enterprise.md).

```bash
D=demo/real AXIOM_AUTH=off AXIOM_DATA_DIR=$D/data AXIOM_DB_URL=sqlite:///$D/data/axiom.db uv run axiom serve --port 8000
```

To rebuild it, download the public models listed there and run
`uv run python scripts/real_models_demo.py MODELS_DIR OUT.json` against an empty API.

To see corrected georeference offsets for IFCs imported before C5, upload a new export with a different
file hash to each affected model. If you only have the original IFCs, upload them to new models in a
separate project, or rebuild the demo against a fresh database. Wait for the upload jobs to finish,
then open Coordination for the new deliveries. Axiom has no in-place georeference refresh: a
byte-identical upload to the same model reuses its stored revision and coordinates.

### CLI

```bash
uv run axiom audit model.ifc --ids requirements.ids --gate      # exit 1 unless the delivery is accepted
uv run axiom audit model.ifc --geometry                         # adds declared-vs-geometric volume check
uv run axiom compare rev1.ifc rev2.ifc rev3.ifc --ids requirements.ids
uv run axiom report <audit-id> --format bcf21 --out issues.bcf  # BCF 2.1 for Revit; bcf = 3.0, or html
uv run axiom quantities model.ifc --by storey --against previous.ifc
uv run axiom digest --project "Tower A" --out digest.md         # open issues per assignee, overdue first
```

### Copilot (optional)

Set `ANTHROPIC_API_KEY` (default model `claude-sonnet-5-5`) or `OPENROUTER_API_KEY` before starting the API.
Without a key the panel is hidden and everything else works. Keys stay on the server.

## Checks

```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest -q
cd apps/web && npm run typecheck && npm test && npm run build && npx playwright test
uv run python benchmarks/run.py --local <folder-of-ifc-files>   # benchmark your own models
```

## Scope

Axiom is local-first: by default it runs single-user without authentication, so keep it on a trusted network or
start it with `AXIOM_AUTH=on` and bearer tokens for a team. Revision matching relies on GlobalId, so a re-export that
renews ids shows as removed plus added. Clash detection covers hard clashes and clearance checks (up to 500 mm) between models only. The tool does no
structural capacity checks and no code-compliance calculations. Read the
[limitations](docs/limitations.md) before using results on a project.

## Stack

Python 3.12 · ifcopenshell / IfcTester 0.9 · FastAPI · Pydantic v2 · SQLAlchemy Core + Alembic · SQLite ·
React · TypeScript · Vite · Tailwind · TanStack Query · ThatOpen Components / web-ifc · Playwright · Docker

## License

MIT, see [LICENSE](LICENSE). Third-party notices are in [NOTICE](NOTICE).
