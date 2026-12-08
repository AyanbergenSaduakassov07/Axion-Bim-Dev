# Standards-first engine — critique, architecture, execution (URGENT)

Decided 2026-11-30 by the owner: Axiom checks only against published, validated standards and the customer's own
requirements. No invented rules decide a delivery. Every check names its source document and clause. Target users:
Gosexpertiza and the Ministry of Industry and Construction (Kazakhstan), Kazakh design institutes, foreign
contractors, EU/UK/US/Asian clients, civil and industrial projects.

## 1. Where Axiom stands today (audit 2026-11-30)

| Layer | Source | Validated? |
|---|---|---|
| IFC schema and EXPRESS where-rules | ISO 16739 via ifcopenshell validator | yes |
| IDS 1.0 checks | buildingSMART IDS via IfcTester; conformance tests in `tests/test_ids_conformance.py` | format yes; content = whatever the customer writes |
| 11 built-in rules (`src/axiom/rules/builtin.py`) | `rules/provenance.py`: 1 `ifc_spec` (GEO-002), 8 `project_rule`, 2 `heuristic` | **no**, Axiom's own policy |
| MHI weights (`score/`, config 2026.11-3) | Axiom | **no** |
| Clash, quantities, beam check | Axiom algorithms; no standard defines clash tolerances | engineering tools, not conformance |

Kazakhstan, verified from public sources:

- Order No. 114 (19 Mar 2026): ТИМСО mandatory in waves from 1 Aug 2026, 1 Jan 2028, 1 Jan 2030.
- Gosexpertiza asks for the model (ЭМ СО) in IFC plus the customer's ИТЗ. Before submission:
  - the file opens without errors;
  - the model meets the ИТЗ by sections and content;
  - the model matches the project documentation;
  - clashes are resolved.
- Gosexpertiza says LOD 200 is enough for the clash check, and that the customer sets the level of detail and the information content.
- The common data environment is Qportal; filing goes through epsd.kz.
- Norms:
  - СП РК 1.02-111-2017 (BIM in a design organisation);
  - СП РК 1.02-114-2018 (requirements by stage; Прил. Д LOD and Прил. Е LOI tables for П/РП/РД);
  - СП РК 1.02-115 (common data environment);
  - СП РК 1.02-116 (documentation from models);
  - СП РК 1.02-117 (expertise procedure);
  - РДС РК 1.02-04-2018 (IFC 2x3 or newer).
- **Resolved 2026-12-01:** the official texts of all BIM СП РК (1.02-111 … 1.02-123) are free on the ЕГФНТД site (`https://new-shop.ksm.kz/egfntd/ntdgo/kds/`, e.g. `…/media/egfntd/ntdgo/SP_RK_1.02-114-2018.pdf`). Прил. Д and Е of 1.02-114 are informative: they become binding through the customer ИТЗ (п. 5.6, 7.4, 7.7). п. 7.12 (IFC export per СТ РК ISO 16739) is normative. KZ pack 0.2 cites Табл. Е.1/Е.2 per spec.

## 2. Critique (ranked)

1. **No national content.** The engine is sound, but it ships no official Kazakh, EU or US requirement set. A ministry pilot today would only show generic checks.
2. **Claims ran ahead of code.** Fixed 2026-11-30:
   - the landing's "KZ ITZ v2" and "checks to ITZ";
   - the README's Prove bullet.

   Still open: the landing pillars Build/MCP, DWG→IFC and Twin are vision, not product. Label them.
3. **Invented rules decide deliveries.** Project rules and MHI feed the gate. A regulator will not accept a score we made up.
4. **No outside validation.** 22 phases are built, but there are no external users or independent models, and the only reviewer is AI (roadmap row "Limited independent user and model evidence").
5. **Gate defaults are uncalibrated** on Kazakh exports. The MHI weights were never checked against expert judgement.
6. **Clash output is noisy:** the 12,242 hits are mostly design-vs-subcontractor duplication.
7. **Missing Gosexpertiza items:**
   - no check of the model against the project documentation;
   - no Qportal / epsd.kz exchange;
   - no ИТЗ authoring tool;
   - no BCF import.
8. **No ISO 19650 workflow:**
   - no container naming or status codes;
   - no CDE states;
   - no COBie.
9. **Scope is spread thin for one founder:** beam check, concept authoring, copilot, landing, video.
10. **Deployment is not government grade:**
    - one SQLite node;
    - token login only;
    - no on-premise package;
    - no evidence for the software registry.

## 3. Principle

**Axiom invents no rules.** Every check that can block a delivery comes from one of three places:

- a published standard (ISO, buildingSMART, CEN, national norm), cited down to the clause;
- the customer's own requirements (ИТЗ / EIR) in IDS;
- an explicit gate policy the project owner signs.

Today's Axiom rules become advisory, labelled "Axiom guidance", and never block by default.

## 4. Architecture

```
            ┌─────────────────────────────────────────────────────────────┐
 L5 process │ ISO 19650 naming/status · BCF 3.0 + BCF API · COBie · CDE   │
            ├─────────────────────────────────────────────────────────────┤
 L4 packs   │ Requirement packs (IDS 1.0) per jurisdiction × object × stage│
            │ KZ (СП РК 1.02-114 Д/Е) · SG IFC+SG · UK · NL ILS · NO · DE · │
            │ US NBIMS/COBie · customer ИТЗ/EIR                           │
            ├─────────────────────────────────────────────────────────────┤
 L3 dict.   │ bSDD: classifications and property dictionaries              │
            │ (Uniclass, OmniClass, CCI, ETIM, national classifiers)      │
            ├─────────────────────────────────────────────────────────────┤
 L2 MVD     │ IFC4 Reference View / Design Transfer View, IFC4X3 infra     │
            ├─────────────────────────────────────────────────────────────┤
 L1 schema  │ ISO 16739 EXPRESS + buildingSMART validation-service rules   │
            └─────────────────────────────────────────────────────────────┘
   Axiom guidance (old project rules, MHI)  →  advisory side panel, never blocks by default
```

Components:

1. **Source registry** (`standards/sources.yaml`, global). Each entry holds:
   - document id, title, edition, issuing body and jurisdiction;
   - licence: whether we may ship its text or only cite it;
   - URL, plus the hash of the copy we hold;
   - verified-by and date.
2. **Packs** (`standards/<jurisdiction>/<pack>/`):
   - IDS 1.0 files plus `sources.yaml` mapping each specification to a definition source, a requirement source and a clause;
   - status runs `pending_source → draft → verified → retired`;
   - CI (`tests/test_standard_packs.py`) refuses a pack when:
     - a specification has no provenance;
     - a property is undefined in a declared IFC version;
     - a `verified` entry has no clause.
3. **Pack resolver.** A project picks jurisdiction, object type (e.g. a school of 600 or more pupils, a bridge of 100 m or more) and stage (П/РП/РД, RIBA stages, LPH). The resolver returns the pack set, versioned and hashed into the certificate.
4. **Conformance results.** Each finding carries pack id@version, source clause and the evaluation state. The certificate lists:
   - every source document and edition;
   - which checks ran and which could not;
   - the signer.
5. **Jurisdiction profiles.** A submission checklist per authority, mapped to automated checks plus manual attestations. Examples: the Gosexpertiza profile (file opens, ИТЗ, documentation match, clashes); the CORENET X profile.
6. **Dictionary service.** Reads bSDD (cached offline) to check that classification codes and property definitions are real codes.
7. **Exchange.** BCF API / OpenCDE APIs, Qportal (when an interface is published) and COBie export.
8. **Gate policy.** Blocks only on L1–L4 plus the owner's signed policy. Axiom guidance and MHI are shown separately.

## 5. Standards inventory

| Domain | Standard | Status in Axiom | Next step |
|---|---|---|---|
| Model format | ISO 16739-1 (IFC2X3, IFC4, IFC4X3 ADD2) | schema + EXPRESS | add buildingSMART validation-service normative rules (verify repo and licence) |
| Requirements | buildingSMART IDS 1.0 | full; conformance suite | IDS authoring UI, ИТЗ→IDS tool |
| Issues | BCF 3.0 / 2.1 | export | import, BCF API |
| Process | ISO 19650-1/-2/-4/-5, EN ISO 19650, national annexes | none | naming and status codes as checks; CDE states |
| Dictionaries | bSDD, ISO 12006-2/-3 | classification present/absent only | code validity via bSDD |
| Handover | COBie (BS 1192-4, NBIMS-US) | none | COBie export + check |
| MVD | IFC4 Reference View, Design Transfer View, IFC4X3 infra views | none | MVD conformance profiles |
| Kazakhstan | Order 114, СП РК 1.02-111/114/115/116/117, РДС РК 1.02-04-2018, Gosexpertiza requirements | ИТЗ template draft 0.1 only | buy texts; LOD/LOI packs by stage; Gosexpertiza profile |
| Russia (adjacent) | СП 328/331/333, КСИ classifier, IFC4 at regional expertise | none | optional pack for RU-standard customers in KZ |
| Singapore | CORENET X, IFC+SG | none | convert the published IFC+SG tables to IDS (public) |
| UK | UK BIM Framework, Uniclass 2015, COBie UK | none | Uniclass via bSDD, COBie |
| EU national | DE BIM Deutschland, NL ILS / BIM basis ILS, NO Statsbygg, DK, FI COBIM | none | packs where public IDS or tables exist |
| US | NBIMS-US v4, GSA, USACE | none | COBie and NBIMS packs |
| China | GB/T 51212, GB/T 51301 | none | research |
| Industrial / infra | IFC4X3 (road, rail, bridge, port), ISO 15926 / CFIHOS for process plants | IFC4X3 opens | IFC4X3 infra packs; CFIHOS is outside IFC, a research item |

Items marked "verify" were not checked against primary sources this session.

## 6. Execution (urgent, ahead of R6–R8 and the vision pillars)

| Phase | Outcome | Main work | Gate |
|---|---|---|---|
| **S0 truth (now)** | Nothing claims more than the code does | Landing and README ITZ claims fixed (done); label vision pillars; gate stops blocking on `project_rule`/`heuristic` unless the owner opts in; source and clause shown in UI, reports and certificate; standards packs dir + provenance test (done) | No public claim without a code path; certificate lists sources |
| **S1 Kazakhstan** | A Gosexpertiza-ready pre-check for wave-1 objects | Official copies of СП РК 1.02-114/117; Прил. Д/Е → IDS per stage and object type; Gosexpertiza profile; ИТЗ template → ИТЗ builder; KK/RU messages; one design-institute pilot; meeting with Gosexpertiza to confirm their checklist | Each specification cites a clause; pilot institute signs off on real projects; Gosexpertiza feedback recorded. **1.02-117 mapped (P23 T32): [kz-sp-rk-1.02-117](kz-sp-rk-1.02-117.md)** — requirements vs checks, pre-check profile, open questions |
| **S2 validated core** | Conformance a buildingSMART auditor recognises | buildingSMART validation-service rules; MVD profiles; IDS test-suite parity kept green; apply for buildingSMART software certification where offered (verify) | Parity with the bSI validation service on its sample files. **Status (P23 T17):** ported from ifc-gherkin-rules @893f827 (MIT): PJS001 (all four scenarios), PJS002, PJS003, PJS101, SPS001, SPS002 (both directions, IfcProject included), SPS005, SPS007 in `src/axiom/rules/bsi.py`; not ported: PJS000, SPS004 (disabled upstream). **P23 T21:** 17 IFC4X3 alignment rules (ALB/ALS) in `src/axiom/rules/bsi_alignment.py`, all 97 upstream fixtures agree; curve-evaluation rules skipped. **P23 wave 5:** 29 more rules (georef, header/typing/semantics, property and quantity sets, representation and MVD scope); skipped GRF004/005/007 (pyproj), IFC101 (fixtures unparseable), LIP002 (geometry kernel) — see [contract-wave5](../p23/contract-wave5.md). **Parity:** all 492 bSI test files for the 54 ported rules agree (`tests/test_bsi_parity.py`, opt-in via `AXIOM_BSI_RULES_DIR`). **W34 (2026-12-08):** SPS003, SPS008 (warning), ALB021–023, ALS010, GEM001 and BRP002 ported; 67 rules, every upstream fixture agrees. **W35:** BRP003 planar faces and SWE001 profile self-intersection, then ALS016/017 segment continuity (71 rules; every enabled upstream rule ported) |
| **S3 dictionaries and process** | Works with ISO 19650 teams | bSDD classification check; ISO 19650 naming/status; COBie export/check; BCF import + BCF API | Round trip with Revit/ACC/BIMcollab; COBie passes a public checker. **ISO 19650 container naming merged 2026-12-01 (P23 T26, [contract-wave6](../p23/contract-wave6.md)): profile + CLI + audit rule; status codes and bSDD open** |
| **S4 international packs** | A foreign contractor can pick their country | IFC+SG, UK, NL, NO, DE, US packs from public sources; jurisdiction resolver | Each pack verified against its published source; one outside user per region |
| **S5 government deployment** | Deployable inside a ministry | On-premise package; PostgreSQL; SSO; audit log export; hosting in Kazakhstan; registry paperwork (verify requirements) | Security review; load test on wave-1 model sizes |

Order: S0 → S1 (owner buys texts in parallel) → S2 → S3 → S4. S5 runs alongside S1 once a ministry pilot is agreed.
The expert-panel review (docs/assessment/2026-11-30-expert-panel.md) adds tasks to these phases.

## 7. Owner actions (blocking)

1. ~~Buy official copies of СП РК 1.02-114/117~~ — done: free on ЕГФНТД (new-shop.ksm.kz), 2026-12-01. Still needed: a Kazakh BIM specialist to review the Прил. Е → IFC mapping in `standards/kz/sources.yaml`.
2. Ask Gosexpertiza for their internal ИТЗ and model checklist, and for any Qportal API.
3. Find one design institute that will run wave-1 projects through Axiom.
4. Decide whether the old Axiom rules stay as advisory or are retired.
