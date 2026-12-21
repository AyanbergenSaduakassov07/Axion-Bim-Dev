# CAD-to-BIM: separate product plan (2026-12-21)

**Status:** this is a plan, and it is not scheduled. CAD-to-BIM will be its own product, planned on its own and connected to Axiom Labs later. Nothing here is urgent.

**Recommendation:**
1. Freeze the existing `src/axiom/cad` code: bug fixes only.
2. Start the product in its own repo once the start gate below passes.
3. Connect the product to Axiom only through an IFC file plus a provenance property set. No Python imports run between the two.

## Start gate (hard)

Do not start the product, and do not add CAD features to Axiom, until the IFC audit engine ships. Shipping means all of these hold:
- the audit module's done gate in `docs/roadmap.md` ("IFC audit module: done gate") is met;
- the P25 pilot hardening exit gates are closed;
- the public Apache-2.0 release is out or explicitly shelved by the owner.

Until then, the only CAD work allowed in Axiom is bug fixes to the frozen `axiom cad-to-ifc` command. The C0 doc-drift fix below also counts.

## Product boundary

| The CAD-to-BIM product does | Axiom (the audit engine) does |
|---|---|
| Reads DXF, DWG (through a converter) and, later, vector PDF plans | Reads IFC only |
| Detects walls, rooms, openings, storeys, columns, slabs, load-bearing walls and beams from layers and geometry | Audits whatever IFC it gets; it does not care where the IFC came from |
| Writes an IFC4 concept model plus a provenance pset and a conversion log | Reads the provenance pset and labels its findings and the KZ report "derived from CAD, unverified" |
| Never claims the model is verified | Never lets CAD-derived data count as verified in the gate or the certificate |

Out of scope for the product: an analytical (structural analysis) model, connections between members, reinforcement, MEP, and authoring or editing in a GUI.

## Interface contract: IFC file in, evidence labelling out

The product emits a standard IFC4 file. Axiom needs nothing else.

- **`Axiom_Provenance` on IfcProject:**
  - `ContractVersion` (starts at "1");
  - `Source` = `CAD`;
  - `SourceFile` and `SourceSha256`;
  - `Converter` (none, ODA or LibreDWG, plus its version);
  - `Tool` and `ToolVersion` (the product's own name and version);
  - `Verified` = false.
- **`Axiom_CadSource` on each element:** `Layer`, `Handle` (the DXF entity handle) and `Assumed` (a list of values that did not come from the drawing, such as `Height=3.0`).
- **What Axiom does with it**, a small change owned by Axiom and done when the product reaches P1:
  - findings on such elements show `Layer` and `Handle` as evidence;
  - `conclusion.py` adds a fixed banner ("Модель получена из чертежа CAD и не проверена; выводы предварительные");
  - the source file and its hash go under "Исходные материалы".
  - An IFC without the pset is treated as authored, as today.
- **Versioning:** the product owns the pset schema, and a breaking change bumps `ContractVersion`. Axiom refuses an unknown major version with a clear message. It never ignores one silently.
- **Delivery:** the product is a CLI first (`cad2bim plan.dwg out.ifc`). Axiom Labs may later call it as a separate service or process. It never runs inside the Axiom web process.

Today the only provenance is one sentence in the IfcProject description (`src/axiom/cad/to_ifc.py`), and nothing in Axiom reads it.

## Repo and release cadence

- **Repo:** its own repo, private until the product licence is decided (see below). The name is undecided; `cad2bim` is a placeholder.
- **Starting code:** the product starts as an extraction of `src/axiom/cad/` (`dxf_plan.py` with 550 lines, `to_ifc.py`), `tests/test_cad_*.py` (40 tests) and the spec builders it uses from `axiom/authoring.py`. The builders are copied, not imported, so the two products do not couple.
- **After extraction:** `axiom cad-to-ifc` is deprecated in Axiom with a pointer to the product, then removed one Axiom release later.
- **Releases:** its own semver and changelog, released when a phase passes its gate, not on Axiom's calendar.
- **Compatibility:** each product release states which `ContractVersion` it emits. Each Axiom release states which versions it reads.
- **Process:** the same two-agent rules as Axiom (worktree per task, a reviewer who did not write the code, one Opus review per finished module).

## Phases (in order; each phase is a set of Sonnet-sized slices with named files and one test)

**P0 · Extract (about 2 days).**
- New repo, copied code and tests, CI green, CLI renamed.
- Emits `Axiom_Provenance` and `Axiom_CadSource` (contract v1).
- Gate: the 40 extracted tests pass, and a test asserts that a wall's `Handle` equals the source LWPOLYLINE's `dxf.handle`.

**P1 · Axiom reads the contract (about 1 day, in the Axiom repo).**
- Provenance reader, evidence on findings and the KZ banner, as described under the interface contract.
- Gate: `test_cad_model_conclusion_has_unverified_banner` passes, and an authored IFC shows no banner.

**P2 · Storeys (the stopped Slice 2c; nothing of it was merged).**
- Storey names come from the markers.
- `--storey-heights 3.3,3.0` sets elevations; the number of values must match the number of storeys. Without it, heights are recorded as assumed.
- Block definitions with their own units are converted with `ezdxf.units.conversion_factor`.
- Gate tests: two storeys with heights `[3.3, 3.0]` give elevations 0.0 and 3.3; a 900 mm door block in a metre drawing gives a 0.9 m opening.

**P3 · Structural members, in this order:**
1. Columns: rectangles, circles or blocks on `column`, `колон` or `S-COLS` layers, 0.15 to 2.0 m.
2. Slabs: closed outlines on `slab`, `плит`, `перекр` or `S-SLAB` layers; thickness from the CLI or assumed. Slabs are never made from wall outlines.
3. Load-bearing walls: walls on `S-WALL`, `несущ` or `КЖ` layers become `SOLIDWALL`.
4. Beams: line pairs or thin rectangles on `beam`, `балк`, `ригел` or `S-BEAM` layers; dashed lines are accepted; depth from the CLI or assumed.

One slice and one test per member type, for example `test_rect_on_column_layer_becomes_ifccolumn`.

**P4 · DWG input.** Blocked on decision L1.
- Detect the converter, convert into a temp dir with a timeout and no shell, and record the converter in the provenance pset.
- Test: a fake `dwg2dxf` on PATH produces the IFC and `Converter=LibreDWG` is recorded. A real conversion test is skipped when no converter is installed.

**P5 · Vector PDF plans.** A one-day spike comes first.
- The spike asks: can `pdfplumber` separate walls from dimensions and hatching without layers?
- A scale must be given explicitly (`--scale 1:100`).
- If the spike fails, write it up and stop.

**Every phase gate also requires:**
- `axiom audit` runs on the produced IFC with no crash;
- each file stays under 800 lines;
- hand-checked counts on two or three real anonymised KZ plans (АР and КЖ, with the owner's permission) are recorded in the release notes.

## Principles

1. Never guess. Units, heights, thicknesses and member sizes come from the drawing or the CLI. Any default goes into `Assumed`.
2. Every skipped entity is a warning in the conversion log.
3. Layers carry the meaning. Geometry alone never makes a structural member.
4. The output is a concept model, labelled unverified end to end.

## Licence decisions (owner sign-off needed)

**L1 · DWG converter.** Recommendation: support both converters, bundle neither, and detect at run time in this order:
1. `--dwg-converter`;
2. ODA, through `ezdxf.addons.odafc.is_installed()`;
3. `dwg2dxf` on PATH;
4. otherwise stop with an error that names both tools.

| | ODA File Converter | LibreDWG (`dwg2dxf`) |
|---|---|---|
| Licence | Proprietary freeware under the ODA EULA. Redistribution and server or SaaS use are unclear and may need ODA membership | GPL-3.0+. Calling it as a separate process does not pass the GPL on to us. Bundling it means shipping GPL binaries with a source offer |
| Fidelity | Industry reference, all DWG versions | R13 to R2018, still marked beta upstream; some entities have gaps |
| Integration | ezdxf 1.4.5 wraps it (`odafc.readfile`) | One subprocess call. Version 0.15 is on the dev Mac (Homebrew) |

- Before P4, the owner reads the current ODA EULA for server use.
- No server-side DWG conversion happens in a hosted Axiom Labs deployment until that is answered.
- Record the outcome as a D-entry in that repo's `DECISIONS.md`.

**L2 · The product's own licence.**
- Options, ranked:
  1. Apache-2.0, like Axiom (recommended if the product stays a free companion tool);
  2. proprietary, if it becomes the paid part of Axiom Labs.
- Decide before the repo goes public.
- The dependencies allow either: ezdxf is MIT and IfcOpenShell is LGPL-3.0 (used as a library, unmodified). The GPL LibreDWG stays an external process.

## Risks and honest unknowns

- **Real drawings.** How KZ offices layer structural (КЖ) plans is unknown. All layer keyword lists above are guesses until checked against real files, and the repo has none.
- **ODA EULA.** The licence rows above come from general knowledge, not from reading the current EULA.
- **LibreDWG on real files.** Whether LibreDWG 0.15 keeps layers, blocks and `$INSUNITS` on real DWGs is untested.
- **Low recall.** Beams and slabs are often drawn as hatches, hidden lines or text only, so recall may be low even when precision is good.
- **Storey heights.** Split-level and per-section heights have no source in 2D drawings other than the CLI.
- **PDF.** Vector PDFs may carry no usable structure; P5 may end at the spike.
- **Two products.** A second product means a second release train for one owner, and the contract between them can drift. Versioning the pset and having Axiom refuse unknown major versions is the guard.
- **KZ specialist review.** The banner wording needs the KZ specialist's check (the same gate as the norm clauses, P25 G-10).

## C0 · housekeeping in Axiom (allowed before the gate)

`docs/cad-to-ifc.md` says unmarked layers go on the lowest storey with a warning. Since 07346c8 the code refuses unmarked geometry next to several storeys (`test_unmarked_geometry_beside_several_storeys_is_refused`). Fix that sentence and add "frozen; moving to a separate product" to the page.
