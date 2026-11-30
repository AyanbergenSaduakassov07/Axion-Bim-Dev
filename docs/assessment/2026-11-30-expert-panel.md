# Expert-panel review — 2026-11-30

A panel tried Axiom for their real jobs:

1. a civil/structural engineer at a Kazakh design institute;
2. an industrial/MEP/steel/piping engineer;
3. a general-contractor BIM manager;
4. a Gosexpertiza reviewer;
5. an EU/UK ISO 19650 coordinator.

It ran the CLI on real models (Revit ARC/STR/MEP, Clinic, Schependomlaan, Chesapeake IFC4X3) and read the code. The lead spot-checked these findings by re-running or re-reading the code:

- EX-01 (beam GrossSurfaceArea of 65,668,407 m²);
- EX-02 (`score/mhi.py`: warnings count only toward coverage);
- EX-05 (`rules/builtin.py:16-17`);
- EX-13 (`certificate.py` is an unkeyed hash).

Fixes are tracked in [P23](../../prompts/P23-standards-engine.md), track Q for engineering correctness and S for standards.

## Verdicts

| Panel member | Verdict | Why |
|---|---|---|
| Civil/structural, KZ institute | pilot | Fast, traceable findings; but ×1000 quantity errors are shown unflagged, there is no rebar tonnage, and the beam check has no limits |
| Industrial/MEP/steel/piping | reject | MEP, piping, plates, piles and fasteners are never checked; no clash inside one model; clearance capped at 500 mm; MEP model scores 93–100 on dimensions never evaluated for MEP |
| GC BIM manager | pilot | Compare, clash triage and BCF fit the coordination cycle; but deleting an element "resolves" its findings, the CLI prints 16k lines, and there is no BCF import or CDE |
| Gosexpertiza reviewer | reject for now | No СП РК / ИТЗ profile, no ЭЦП signature, no Qportal path, single-node SQLite, and the gate rejects every real export when no stage is set |
| EU/UK ISO 19650 | reject / watch | IDS and BCF are strong; but there is no 19650 naming or status, no COBie, no MVD, no classification validation, and an IFC4 IDS skips IFC2X3 models silently |

Strengths confirmed:

- every report records the file hash, ruleset, IDS hash and engine version;
- every finding carries its GlobalId and evidence;
- missing data shows as `insufficient_data`, never a silent pass;
- the gate returns undecided when IDS was not evaluated;
- MAT-001 findings are accurate (461 bar joists really have no material).

## Issues

| ID | Sev | Track | Problem | Fix |
|---|---|---|---|---|
| EX-01 | blocker | Q1 | Quantities show IfcSlab GrossVolume 146,939.89 m³ against net 146.94, and IfcBeam GrossSurfaceArea 65,668,407 m², with no flag. QTO-002 only tests the first volume (`quantities/plausibility.py:18,47`) | Plausibility on every Qto quantity (Gross ≥ Net, within ×2 of geometry, areas vs dimensions); mark rows suspect and leave them out of totals by default |
| EX-02 | major | Q2 | 0 of 1087 classified still scores the classification dimension as "redistributed"; 122 pass + 4028 warn scores 100. Warnings never lower the score (`score/mhi.py`) | Score CLS-001 as a fail, or show the % classified |
| EX-03 | major | Q3 | An IDS with `ifcVersion="IFC4"` is not_applicable on IFC2X3 with no explanation; `IFCWALL` does not match IfcWallStandardCase | Warn about schema mismatch; ship multi-version IDS (the KZ pack already does) |
| EX-04 | major | Q4 | Element deletion counted as "resolved" (50 of 50 on Clinic revB) | New `withdrawn` event, kept out of the resolved KPI |
| EX-05 | major | Q2 / S | Rules cover only wall, column, beam, slab, member, footing; 4,400+ MEP and plate elements unchecked yet scored 100 | Discipline packs (MEP systems/ports, steel plates/fasteners, piles, stairs, railings); show "not applicable to N% of elements" |
| EX-06 | major | Q2 / S4 | IFC4X3 bridge: MHI 100, no infrastructure checks | Infrastructure pack; cap or label MHI when entity coverage is low |
| EX-07 | major | Q5 | Gate rejects every real export when no stage is set (exporter where-rules) | Stage required at upload; map severity to buildingSMART validation outcomes |
| EX-08 | minor | Q1 | `quantities --by material` prints only a header when the model has no Qto sets | Say so and suggest `--geometry` |
| EX-09 | minor | Q6 | `audit` prints every finding (16,435 lines); merged column header | Summary by default, `--findings` flag |
| EX-10 | major | Q1 | 3,680 rebars: volume only, no mass | Mass by grade and diameter |
| EX-11 | minor | S5 | Performance untested above 50 MB | Benchmark at 500 MB within the 8 GB cap |
| EX-12 | blocker | S1 | No СП РК profile, no ИТЗ builder; 10 of 11 rules are Axiom policy | Gosexpertiza profile per stage with clause references; ИТЗ→IDS builder |
| EX-13 | blocker | S1/S5 | Certificate is an unkeyed SHA-256; no ЭЦП/NCALayer; no Qportal package | ЭЦП signing via NCALayer; Qportal submission package (IFC + ИТЗ + report) |
| EX-14 | blocker | S5 | Single SQLite node, auth off by default, no SSO | PostgreSQL, SSO, KZ hosting, air-gapped build |
| EX-15 | major | Q7 | Clash only between models, clearance ≤ 0.5 m, first Body only, no insulation or maintenance zones | Clash inside one model by class or system, larger clearances, insulation offsets, spaces as zones |
| EX-16 | major | Q8 | Beam check: M and δ only; no σ, shear, L/250 or load combinations; uses max(Ix, Iy) | Add limits with stated assumptions, or keep it labelled a demo |
| EX-17 | major | Q9 | IFC2X3 ePSet_MapConversion ignored; map conversions compared by exact equality; no KZ CRS check | Read the pset, compare with a tolerance, validate the CRS |
| EX-18 | major | S3 | No 19650 naming or status, CDE, BCF import, COBie or bSDD | S3 |
| EX-19 | minor | S2 | No MVD conformance | S2 |
| EX-20 | minor | Q7 | Clash status only `approved`; no assignee or due date | Reuse the issues workflow |

Not covered: the web UI in a browser, the clash and API runs, models over 50 MB. Raw outputs were kept in the session scratchpad only.
