<div align="center">

<a href="https://axiomlabs.pages.dev"><img src="docs/readme/hero.svg" alt="Axiom BIM. Your agent builds it. Axiom proves it." width="100%"></a>

<br>

[![CI](https://github.com/AyanbergenSaduakassov07/Axion-Bim-Dev/actions/workflows/ci.yml/badge.svg)](https://github.com/AyanbergenSaduakassov07/Axion-Bim-Dev/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-ECEAE4?labelColor=0F1110)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-FF5B1F?labelColor=0F1110&logo=python&logoColor=white)
![React + TypeScript](https://img.shields.io/badge/react-typescript-ECEAE4?labelColor=0F1110&logo=react&logoColor=white)
![IFC4](https://img.shields.io/badge/IFC-2X3%20%C2%B7%204%20%C2%B7%204X3-FF5B1F?labelColor=0F1110)

**[Website](https://axiomlabs.pages.dev)** &nbsp;·&nbsp;
**[Status](#where-it-stands-december-2026)** &nbsp;·&nbsp;
**[How it works](#how-an-audit-works)** &nbsp;·&nbsp;
**[Real models](#proof-on-real-models)** &nbsp;·&nbsp;
**[Vision](#the-vision)** &nbsp;·&nbsp;
**[Quickstart](#quickstart)** &nbsp;·&nbsp;
**[Roadmap](docs/roadmap.md)**

**English** &nbsp;|&nbsp; [Русский](README.ru.md)

</div>

<br>

> [!NOTE]
> **Axiom checks building models, not buildings.** It measures the *information quality* of an IFC
> delivery: is every element there, named, classified, made of something, in the right storey, with the
> properties the client asked for. It never claims structural safety.

## In one sentence

AI agents and authoring tools now produce building models faster than anyone can check them. **Axiom is the
checker:** it audits every IFC delivery against the client's requirements, tracks what changed since the last
revision, and records the result with a SHA-256 checksum (not a digital signature) and evidence a reviewer can open.

On a real buildingSMART revision pair, Axiom catches the architect's fix: **42 of 47 walls gained the required
`FireRating`**. The health index climbs from 75.2 to 91.1, and Axiom names the five walls still missing it.

<p align="center">
  <img src="docs/images/real-quality.png" alt="Quality Center on the Revit sample office: delivery rejected by 66 critical findings, health index by dimension" width="100%">
</p>

## Where it stands (December 2026)

**Ready for a supervised pilot with one design institute. Not yet for unsupervised use by an expertise body.**

| Area | State |
|---|---|
| **Ingestion** | Pilot-ready. 21 of 22 real exports from a pilot run ingested (up to 73 MB and 11k elements, 4–154 s); IFC4X2/X1 drafts get a clear 400 ([pilot e2e](docs/assessment/2026-12-01-pilot-e2e.md)) |
| **Rules** | 11 Axiom rules, 73 buildingSMART validation rules ported, IDS 1.0, property-consistency checks, plus advisory checks outside the score: openings (OPN), space boundaries and geometric closure (SPB), classification format and bSDD lookup (CLS-002/003), declared MVD and RV 1.2 entity scope (MVD-001/002) |
| **Kazakhstan (S1)** | СП РК 1.02-114 Annex Е pack, 1.02-117 mapped (30 checks: 9 automated, 11 process), МГН accessibility from СП РК 3.06-101, model sections, findings and quantities as XLSX. Norm texts are licensed and stay out of git |
| **KZ review (draft)** | Model passport and ТЭП per СП РК 3.02-101 / 3.02-107 (storeys, footprint, volume, gross and net area), ИТЗ builder as IDS, Gosexpertiza pre-check card (СП РК 1.02-117), automated pre-check note structured after Order 225 (not an expert conclusion), with clause quotes, door exit roles from positive evidence only (external boundary or stair), Russian and Kazakh needs-input lines |
| **KZ norms (draft)** | Register of 41 norm documents with clause quotes. Axiom implements 205 of 248 checkable clauses: 19 are derived from the model (geometry or standard IFC properties) and 186 are confirmed by a project flag the user declares in `Axiom_KzNorm`. Outcomes are pass / fail / not applicable / insufficient data. The checks are advisory and the register is `draft`, not yet signed off by a KZ specialist. The [W52 corpus sweep](docs/p25/w52-corpus-sweep.md) ran on 62 of 63 real IFC files (IFC2X3, IFC4, IFC4X3; building, MEP, road, rail, bridge). |
| **Verdicts** | The gate stays *undecided* while a required input is missing and lists "Decidable after: …" per rule (D-59), so it never passes silently |
| **Large models** | Above 4,000 elements the viewer reveals storey by storey (11k-element hospital: 3D ready in 8.2 s, no main-thread task over 1 s) |
| **ISO 19650** | UK NA container naming, suitability and revision codes on upload, CDE states, TIDP/MIDP delivery-plan check against the latest revisions |
| **Team** | Password sign-in, invite links, roles, personal API tokens, project audit log; auth-on e2e passes with two browser contexts |
| **AI** | Copilot dock (⌘J / Alt+J) on Anthropic, OpenRouter or Gemini; Axiom Labs MCP server lets an agent author a multi-storey IFC and audit it |
| **CI** | Ruff, pytest, web unit tests and Playwright end-to-end tests |

**Before a wider rollout (owner sign-offs, not code):** KZ structural engineer review of the beam and frame checks,
a native linguist pass on the Russian and Kazakh UI, a KZ BIM specialist review of the standards packs, a meeting
with Gosexpertiza, and a pilot institute agreement. Open items are tracked in the [roadmap](docs/roadmap.md).

### What's next

Gap register: [credibility-plan.md](docs/standards/credibility-plan.md) (G-01…G-53).

| Next | Gap | Who |
|---|---|---|
| bSDD cache for a Kazakh classifier, once one is published | G-15 | external |
| KZ specialist review of packs, Gosexpertiza meeting, pilot agreement, ЭЦП signing | P0 | people |

## Why it exists

On a construction project, design firms hand over IFC models at every stage. Someone on the receiving side
signs them off before those models feed quantities, coordination and drawings. Today that check is manual,
or it runs in desktop tools that cost thousands per seat and give answers no one can reproduce.

And the deadline is real. **Kazakhstan's Order No. 114 (19 March 2026)** makes BIM mandatory in three waves:

| From | Objects |
|---|---|
| **1 August 2026** | Schools for 600+ pupils, airports, tunnels and metros, bridges of 100 m+, unique objects |
| **1 January 2028** | Housing of 6+ floors, hospitals, energy, category I and II roads |
| **1 January 2030** | Every object except responsibility level 3 |

Every one of those models needs a reviewer. Axiom gives that reviewer three answers, in English, Russian or
Kazakh:

<table>
<tr>
<td width="33%" valign="top">

### Can we accept it?
Accepted, accepted with comments, rejected, or **not decided** when a required check could not reach a
verdict. The result is recorded with a SHA-256 checksum: a result record, not a digital signature and not a regulated certificate.

</td>
<td width="33%" valign="top">

### What exactly is wrong?
Every finding carries the element's GlobalId, the rule and its version, expected vs actual values, and the
evidence. One click focuses it in 3D.

</td>
<td width="33%" valign="top">

### What changed?
Each finding is tracked across revisions as `new`, `resolved`, `persistent`, `recurring`, `changed` or
`uncertain`, even when the authoring tool renews ids.

</td>
</tr>
</table>

## How an audit works

<img src="docs/readme/pipeline.svg" alt="Six steps: ingest, extract, validate, score, compare, certify" width="100%">

Every upload runs in a supervised subprocess with time and memory limits, so a malformed 50 MB file can't take
the API down. The pipeline is deterministic: the same file, ruleset and config always give the same findings.

<details>
<summary><b>The seven dimensions of the Model Health Index</b></summary>

<br>

| Dimension | Weight | Asks |
|---|---:|---|
| Property completeness | 20 % | Are the required properties filled? |
| IDS compliance | 20 % | Does the model meet the client's IDS 1.0 requirements? |
| Geometry integrity | 15 % | Does every element have a 3D body and a sane placement? |
| Spatial integrity | 15 % | Is every element contained in a storey, with unique storey names and elevations? |
| Material completeness | 15 % | Is every element made of something? |
| Model consistency | 10 % | Do declared and geometric quantities agree? |
| Classification quality | 5 % | Is every element classified? |

Config version `2026.11-3`. Checks that couldn't run lower the **coverage**, never the score
([formula](docs/PLAN.md)).

</details>

## The delivery gate

<img src="docs/readme/gate.svg" alt="Four verdicts and a checksum-recorded result" width="100%">

A perfect score with one unresolved required check stays **not decided**. Waivers can't waive a check that
never ran. The result record hashes the file, ruleset, IDS, policy and evidence manifest, so anyone can verify
later what exactly was recorded. In CI, `axiom audit --gate` fails the job unless the delivery is accepted.

## Revisions that remember

<img src="docs/readme/lifecycle.svg" alt="Finding history across three revisions: recurring, resolved, new, persistent, uncertain" width="100%">

A finding whose check lost its inputs in the new revision is `uncertain`, not `resolved`. That rule is what
keeps a clean-looking re-export from hiding the problem it just stopped reporting.

<img src="docs/readme/identity.svg" alt="Re-export matching: a removed and an added column paired with 0.95 confidence" width="100%">

Revit and other authoring tools often renew GlobalIds on re-export, so the same column looks removed and
added. Axiom scores likely pairs by tag, position, storey, material, name and property overlap. An editor
confirms or rejects each one; nothing is matched without a human. After a re-compare, the finding history
follows the element, and a rejection stays rejected.

## Proof on real models

> **23 real revisions. 758 steps. 0 failures.**

The enterprise run (2026-11-21) took **6 projects, 0.3 to 65 MB, IFC2X3, IFC4 and IFC4X3** through every
capability:

- **Schependomlaan** housing: design model, 4D weekly models and five subcontractors
- **US Army ERDC** clinic
- **Autodesk Revit** architecture and structure samples
- **TU Wien** and **KIT** research models
- **Chesapeake Bay Bridge-Tunnel**, 28 km of infrastructure

A 65 MB model audits in 30 s. A six-model clash run finds 12,242 hits in 112 s. Full numbers:
[RESULTS-enterprise](benchmarks/RESULTS-enterprise.md).

### What it caught

| In the models | In Axiom |
|---|---|
| Revit wrote wall volumes twice, once in mm³ under a declared m³ unit: **off by 10⁹** | The run found **5 defects in Axiom itself**, all fixed with regression tests |
| The architectural and structural IfcSite origins sit **25.85 km apart** | A [civil-engineer walkthrough](docs/user-test.md) found 3 more, fixed the same day |

<table>
<tr>
<td width="50%"><img src="docs/images/real-revisions.png" alt="Revision comparison r1 to r2"></td>
<td width="50%"><img src="docs/images/real-coordination.png" alt="Clash detection and coordination checks across architecture, structure and MEP"></td>
</tr>
<tr>
<td align="center"><sub>Revision comparison: 42 findings resolved, MHI +15.8</sub></td>
<td align="center"><sub>Coordination: 2,427 clashes, grid and level checks per СП РК 1.02-117</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/images/real-schependomlaan-3d.png" alt="Schependomlaan design model in the 3D viewer"></td>
<td width="50%"><img src="docs/images/quality-3d.png" alt="Findings coloured on the 3D model"></td>
</tr>
<tr>
<td align="center"><sub>Schependomlaan, week 37, in the browser viewer</sub></td>
<td align="center"><sub>Findings coloured on the model</sub></td>
</tr>
</table>

<details>
<summary><b>More screens</b></summary>

<br>

| | |
|---|---|
| ![Overview](docs/images/overview.png) | ![Explorer](docs/images/explorer.png) |
| Project portfolio | Hospital R8 (73 MB Revit export) in the explorer |
| ![Revisions](docs/images/revisions.png) | ![Copilot](docs/images/copilot.png) |
| Revision history | Copilot with checked citations |

</details>

## Everything it does

| | Capability | |
|:-:|---|---|
| 🧾 | **Extraction** | Elements, property sets, materials, classifications, quantities, units and spatial structure into versioned snapshots |
| ✅ | **Validation** | IFC schema and EXPRESS rules, IDS 1.0 via IfcTester, 73 buildingSMART validation rules (georeferencing, semantics, psets, representation, IFC4X3 alignment) ported, 11 deterministic Axiom rules (naming, materials, classification, containment, storeys, 3D body, placement outliers, quantities, declared vs geometric volume) and advisory property-consistency checks |
| 📚 | **Source on every finding** | Each finding names its source kind, reference, edition and clause; Axiom's own rules are labelled *Axiom guidance*. Result records list every source and IDS hash. Standards packs resolve per project and jurisdiction: Kazakh СП РК 1.02-114 Annex Е, МГН accessibility (СП РК 3.06-101), ИТЗ template, bSI IFC common psets |
| 🔬 | **Evidence-grade audits** | A missing input is `insufficient_data` with the exact missing item, never a pass. Every audit freezes a hashed evidence manifest |
| 📈 | **Model Health Index** | Seven weighted dimensions, versioned config, separate coverage |
| 🛂 | **Delivery gate** | Per-project, per-stage policy from concept to as-built, checksum-recorded result record, CI exit code. Axiom guidance rules add comments but never reject a delivery |
| 🔁 | **Revisions** | Diff, finding history, MHI waterfall, recurring-issue detection, re-export matching |
| 💥 | **Clash detection** | Hard clashes and clearance up to 2 m, between discipline models or inside one (ducts against beams). Spaces can act as clearance zones: inside a zone is soft, crossing its boundary is hard, coloured apart in 3D. Insulation thickness is added when the model states it. Clash groups become tracked issues. BVH tree in world metres, BCF export |
| 🧭 | **3D viewer** | ThatOpen / web-ifc in the browser: mouse-first navigation (drag to orbit, right-drag to pan, double-click to set the pivot), click a finding to focus the element, colour by finding, section box, point-to-point measure, federated models, storey-by-storey reveal for large models |
| 🗂️ | **Issues** | State, assignee, due date, waivers, full history, Markdown digest per assignee |
| 🔄 | **BCF 3.0 / 2.1** | Stable topic GUIDs; every viewpoint carries the GlobalId *and* the Revit ElementId, so issues open on the element in Revit, ACC, BIMcollab and Solibri ([Revit workflow](docs/revit.md)). Import works too: a returning topic updates its issue, comments join the history, unknown GUIDs are reported, never dropped |
| 📊 | **XLSX exports** | Findings, quantities grouped by any property, and model sections as spreadsheets |
| 📋 | **COBie 2.4** | Contact, Facility, Floor, Space, Zone, Type, Component and System sheets as a CSV zip or xlsx; missing required cells and empty required sheets are counted per sheet |
| ✏️ | **Controlled edits** | Typed property edits: preview, approval, new revision with the original hash kept, undo |
| 📐 | **Beam check** | One simply supported beam under UDL from the IFC axis: bending and shear stress, deflection against an assumed L/250. Rectangular, I and arbitrary polygon sections, rolled to any angle. Always labelled *engineering aid, not a code check* |
| 🏗️ | **Concept authoring** | A structured brief becomes a one-storey IFC4 concept model that enters the audit loop |
| 🔌 | **Axiom Labs MCP server** | `axiom-mcp` gives Claude Code (or any MCP client) tools to author a multi-storey IFC4 building (walls, doors, windows, slabs, spaces, columns, beams, stairs, furniture, coloured surfaces), copy typical floors, upload it and read the audit back. A 6-storey office with interiors scores MHI 93.75 |
| 🌐 | **Coordination** | Every discipline side by side: units, georeferencing (IFC4 and IFC2x3), storey levels |
| 👥 | **Team access** | Viewer, editor and owner roles; non-members get 404; backups and quotas |
| 🗣️ | **Three languages** | App, reports and finding messages in English, Russian and Kazakh |
| 🤖 | **Copilot** *(optional)* | Read-only assistant in a dock (⌘J / Alt+J) that answers through tools over stored results; Anthropic, OpenRouter or Gemini key; data leaves the server only with egress on and per-question consent; a post-check strips any element id it didn't see |
| 📐 | **CAD to IFC** *(early, [details](docs/cad-to-ifc.md))* | `axiom cad-to-ifc plan.dxf out.ifc` derives a concept model (walls, labelled rooms) from a 2D DXF plan; units come from the file or an explicit flag, never a guess; anything it cannot read is listed as a warning |

## How it compares

Axiom does not replace a mature rule-checking desktop tool or an issue tracker. It targets a gap they leave open: an open, self-hosted checker that knows Kazakhstan's expertise workflow.

| | Axiom | Solibri | BIMcollab |
|---|---|---|---|
| License | Apache-2.0, self-hosted | Commercial | Commercial, cloud |
| Core job | Audit, delivery gate, KZ review drafts | Rule-based model checking | Issue management around models |
| IFC checks | bSI schema, IDS, clash, completeness | Large built-in ruleset | Via its own tools |
| Kazakhstan norms (СП РК) | Draft register with advisory checks, not yet signed off | None built in | None built in |
| Maturity | Pilot stage | Established | Established |

Statements about other products reflect their public positioning as we understand it; check their sites before relying on them.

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

Five rules the code enforces ([all decisions](docs/DECISIONS.md)):

1. **The backend is the source of truth.** The viewer renders and the LLM explains; neither computes an
   engineering result.
2. **Strict layering.** Routes → services → repositories. The CLI uses the same services.
3. **IFC never runs inside a request.** Parsing and geometry live in bounded subprocesses.
4. **No false passes.** `pass | fail | warning | not_applicable | not_evaluated | insufficient_data | error`,
   shown apart everywhere.
5. **Reproducible findings.** Stable identity keys; every finding records the rule version and config.

## The vision

<img src="docs/readme/vision.svg" alt="Build, prove, convert, operate: one loop for the life of a building model" width="100%">

Models are about to be written by agents. Claude Code, Codex and Cursor can already generate IFC, and they
will produce it faster than any team can review. The bottleneck moves from *making* a model to *trusting*
one. Axiom is built to be the trust layer:

- **Build.** Axiom as an MCP server any coding agent can call: generate and check work today (`axiom-mcp`), fix and record the result come next (roadmap, not part of the pilot).
- **Prove.** What runs today: audit, compare, clash, gate, certify. A customer's information requirements
  (ИТЗ / EIR) are checked when written as IDS; a draft Kazakh ИТЗ template pack ships today; СП РК packs follow once the official texts are in hand.
- **Convert.** Old DWG and PDF plans back as clean, checked IFC4.
- **Operate.** Element ids that never drift between revisions, so sensors and work orders stay on the right
  wall of the digital twin.

The stage-by-stage plan and every open limitation live in the [roadmap](docs/roadmap.md).

## Quickstart

**One minute, no server:** `uv sync && uv run axiom audit model.ifc --stage design` prints the verdict, findings and the delivery gate for any IFC file.

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22+.

```bash
uv sync
uv run axiom serve --port 8000            # API + job runner; data in ./data (AXIOM_DATA_DIR to change)
cd apps/web && npm ci && npm run dev      # http://localhost:5173
```

Or with Docker: `docker compose up --build`, then open http://localhost:3000.

<details>
<summary><b>Demo with real models</b></summary>

<br>

Fastest path: `bun run dev` from the repo root starts the API and the web UI and opens the browser. It uses
the real-model demo database in `demo/real/` when present.

The local `demo/` folder (gitignored) holds sample models and a preloaded walkthrough project:

```bash
AXIOM_DATA_DIR=demo/data uv run axiom serve --port 8000
cd apps/web && npm run dev                # open "Office Building – Revit sample"
```

The best story: upload `Ifc4_Revit_ARC.ifc`, then `Ifc4_Revit_ARC_FireRatingAdded.ifc` as revision 2, with
`examples/ids/structural-basic.ids`. Without the folder, `uv run python scripts/e2e_fixtures.py /tmp/axiom-models`
generates a small deterministic set. The [demo script](docs/demo-script.md) walks through it.

The enterprise demo in `demo/real/` holds the projects of [RESULTS-enterprise](benchmarks/RESULTS-enterprise.md) plus the
complex models from the [pilot test](docs/assessment/2026-12-01-pilot-e2e.md): a 73 MB Revit hospital and a school
checked against the KZ ИТЗ pack, MEP added to the buildingSMART Revit office (ARC, STR, MEP in one project), the IFC4X3
Viadotto Acerno, the buildingSMART IFC4.3 road/rail/bridge scene, a Tekla steel structure with two revisions, a heritage
castle and an Archicad office with its FM model. Heavy MEP projects: West Riverside Hospital (7 IFC4 disciplines,
214 MB: electrical circuits and lighting, plumbing, ducts, fire alarm, sprinklers), LTU A-House (9 MagiCAD models,
419 MB, local testing only: licence not confirmed), and Autodesk 210 King (148 MB). Each
building appears once: the seed refuses a file whose bytes were already uploaded under another name. Start it with:

```bash
D=demo/real AXIOM_AUTH=off AXIOM_DATA_DIR=$D/data AXIOM_DB_URL=sqlite:///$D/data/axiom.db uv run axiom serve --port 8000
```

To rebuild it, download the public models listed in both documents (pilot models go in `demo/real/pilot-models/`) and run
`uv run python scripts/real_models_demo.py MODELS_DIR OUT.json` against an empty API. Existing project names are
skipped (409), so a rerun only adds what is missing.

</details>

<details>
<summary><b>CLI</b></summary>

<br>

```bash
uv run axiom audit model.ifc --stage design --ids requirements.ids --gate  # exit 1 unless accepted
uv run axiom audit model.ifc --stage unknown --geometry                    # strict schema checks and volume comparison
uv run axiom compare rev1.ifc rev2.ifc rev3.ifc --ids requirements.ids
uv run axiom report <audit-id> --format bcf21 --out issues.bcf  # BCF 2.1 for Revit; bcf = 3.0, or html
uv run axiom quantities model.ifc --by storey --against previous.ifc
uv run axiom digest --project "Tower A" --out digest.md         # open issues per assignee, overdue first
uv run axiom cobie model.ifc --format xlsx -o cobie.xlsx        # COBie 2.4 handover sheets; csv = zip of CSVs
```

</details>

<details>
<summary><b>Copilot (optional)</b></summary>

<br>

Set `ANTHROPIC_API_KEY` (default model `claude-sonnet-5-5`), `OPENROUTER_API_KEY` or `GEMINI_API_KEY`
(`gemini-2.5-flash`) before starting the API, plus `AXIOM_COPILOT_EGRESS=on` to allow sending questions to
the model (`bun run dev` turns it on for the demo). Without a key the dock shows a setup card and everything else
works. Keys stay on the server.

</details>

<details>
<summary><b>Axiom Labs MCP server</b></summary>

<br>

```bash
claude mcp add axiom-labs -- uv run --directory "$PWD" --extra mcp axiom-mcp   # register in Claude Code
bun run dev                                                                      # the API the tools upload to
```

Then ask the agent for a building ("a 6-storey office, 36 × 18 m, core with stair and WCs, open offices and
meeting rooms"). Tools: `create_building`, `add_elements`, `copy_storey`, `building_summary`, `save_ifc`,
`upload_to_axiom`, `list_projects`, `audit_summary`. Env: `AXIOM_API_URL`, `AXIOM_WEB_URL`, `AXIOM_TOKEN` (auth on).
Geometry is concept-level and not for construction.

</details>

## Engineering quality

| | |
|---|---|
| **Tests** | Backend tests on generated IFC fixtures with golden `expected.yaml` results, a known-answer corpus for every evidence state ([fixture matrix](docs/archive/p15/fixture-matrix.md)), web unit tests and Playwright end-to-end tests. CI runs them on every push |
| **Copilot safety** | Live evaluation suite, prompt-injection fixtures, citation post-check. Model output never reaches the database |
| **Security** | Host allowlist against DNS rebinding, Origin check on writes, XML entity expansion blocked in IDS, strict CSP, non-root containers, rate limits ([release check](docs/release-check.md)) |
| **Tooling** | uv, ruff, Alembic migrations, typed OpenAPI client generated for the frontend |

```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest -q
cd apps/web && npm run typecheck && npm test && npm run build && npx playwright test
uv run python benchmarks/run.py --local <folder-of-ifc-files>   # benchmark your own models
```

<details>
<summary><b>Repository layout</b></summary>

<br>

```
src/axiom/      backend: api/ → services/ → repo/; extract, rules, ids, score, revision, report, jobs, copilot
apps/web/       React + TypeScript web app, 3D viewer, Playwright e2e
apps/landing/   axiomlabs.pages.dev
tests/          pytest suite; fixtures/ holds generated IFCs with golden expected.yaml
benchmarks/     timings on public models (results in RESULTS*.md)
examples/       sample IDS requirements and model sources
scripts/        dev launcher, OpenAPI export, e2e seeding, BCF verification bundle
docs/           roadmap, architecture, decision log, limitations, gap register (standards/),
                assessments; finished phases in docs/archive/ (index: docs/README.md)
prompts/        agent orchestration guide and phase queue
```

</details>

## Honest scope

Axiom is local-first: by default it runs single-user without authentication, so keep it on a trusted network or
start it with `AXIOM_AUTH=on` and bearer tokens for a team. Re-export matching suggests pairs; it never merges
elements on its own. Clash detection covers hard clashes and clearance checks up to 2 m, between models or inside one.
**Scope of the norm checks.** Axiom runs advisory checks of the model's information against individual clauses of Kazakhstan norms (draft register). It does not establish compliance with the norms. **No code-compliance calculations.** The beam check is an engineering aid for one simply supported beam, not structural design. Read the [limitations](docs/limitations.md)
before using results on a project.

## Built with

Python 3.12 · ifcopenshell / IfcTester 0.9 · FastAPI · Pydantic v2 · SQLAlchemy Core + Alembic · SQLite ·
React · TypeScript · Vite · Tailwind · TanStack Query · ThatOpen Components / web-ifc · Playwright · Docker

## Contributing

Issues and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately, see [SECURITY.md](SECURITY.md). Norm-register corrections from Kazakh construction specialists are especially valuable.

## Author

<table>
<tr>
<td width="120" align="center"><img src="apps/landing/public/logo.svg" width="72" alt="Axiom Labs"></td>
<td>

**Ayanbergen Saduakassov**, founder of Axiom Labs.<br>
Civil engineering student in Kazakhstan. Axiom is the reviewer every IFC delivery deserves: it reads every
element, shows its evidence and never pretends a check passed.

[axiomlabs.pages.dev](https://axiomlabs.pages.dev) &nbsp;·&nbsp; [GitHub](https://github.com/AyanbergenSaduakassov07)

</td>
</tr>
</table>

**Send us the model you think is clean.** Pilots for design firms, general contractors and owners open now
through the [website](https://axiomlabs.pages.dev).

## License

Apache-2.0 © Ayanbergen Saduakassov. See [LICENSE](LICENSE); third-party notices in [NOTICE](NOTICE).

<br>

<img src="docs/readme/footer.svg" alt="Your agent builds it. Axiom proves it." width="100%">
