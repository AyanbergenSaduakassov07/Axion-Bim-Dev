# Axiom BIM onboarding for checking institutions

Use this guide to run a self-hosted pilot and review an IFC delivery independently. Axiom checks IFC information quality and completeness against the configured delivery policy. The [README](../../README.md) records readiness for a supervised pilot with one design institute. Independent operation by an expertise body is not yet supported: the pilot runs with vendor support, and the institution's IT administrator and expert follow this guide together with that support. Russian and Kazakh versions with the support contact block: [onboarding.ru.md](onboarding.ru.md), [onboarding.kk.md](onboarding.kk.md) (machine-drafted, pending native review). Keep official decisions in your institution's qualified review process.

## Prerequisites

- A single host in your institution's approved environment, with Docker Engine and Docker Compose, the Axiom source checkout, and access to the images and packages required to build it.
- An approved hostname that resolves from reviewers' browsers, a TLS certificate they trust, and a backup destination writable by the API container's UID 10001. Allow space for the SQLite database, IFC files and backups. Preflight requires at least twice the upload limit free on the IFC storage filesystem.
- A non-sensitive IFC export for the first run and, if the project requires IDS, the client's Information Delivery Specification as an `.ids` file. IFC2X3, IFC4 and IFC4X3 are supported. The upload screen recommends IFC4 Reference View for a first export from Revit or Archicad.

## Install and start

Run from the repository root. Follow the [TLS deployment guide](deploy-tls.md) to set the hostname in the Caddy configuration and choose a certificate. Set `AXIOM_ALLOWED_HOSTS` in the Compose `.env` to that same hostname, without a scheme or port. The supplied TLS override sets `AXIOM_AUTH=on` and passes the allowlist to the API.

In your local [TLS Compose configuration](../../deploy/docker-compose.tls.yml), add `AXIOM_COPILOT_EGRESS=off` to the existing `api.environment` list and add an `api.volumes` entry mounting your approved host backup directory outside the checkout at `/backups`. Set the quota in the Compose `.env`; base Compose passes it and `AXIOM_MAX_UPLOAD_MB` to the API.

```bash
AXIOM_PROJECT_QUOTA_MB=2048
```

The 2048 MB quota is the example from the [operator runbook](runbook.md). Set a positive value that fits your storage budget. The default `AXIOM_MAX_UPLOAD_MB` is 500. If you change it, set it in `.env` and align the upload limits in both the TLS proxy and the bundled web nginx. Base Compose sets `AXIOM_DATA_DIR=/data` on the persistent `axiom-data` volume. By default, `AXIOM_DB_URL` resolves to the SQLite database at `/data/axiom.db`.

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml build
docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml run --rm --no-deps api axiom doctor --host 0.0.0.0 --backup-dir /backups
```

Preflight prints `Pilot preflight passed.` and exits 0, or lists each problem and exits 1. Fix every listed item and rerun it before starting the stack:

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml up -d
```

Check the HTTPS redirect and HSTS as described in the [TLS deployment guide](deploy-tls.md). Leave the web and API ports unpublished and use the HTTPS proxy as the browser entry point. The unauthenticated liveness endpoint is `GET /api/v1/livez`.

Create the first reviewer account, replacing `pilot-reviewer` with the chosen username. `user add` prints the new user ID. The password command prompts interactively. Passwords must be 12 to 128 characters and differ from the user name; the CLI and the API both enforce this. `user add` on an existing name reports `user <name> already exists`, and `user passwd` on an unknown name reports `no such user`.

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml exec api axiom user add pilot-reviewer
docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml exec api axiom user passwd pilot-reviewer
```

## First project and upload

1. Sign in at the configured HTTPS address. In **Projects**, enter a project name and select **Create project**.
2. Under **Models**, enter a name for one discipline, such as Architecture, select the section if applicable, and select **Create model**.
3. Drop the `.ifc` or `.ifczip` file into the upload area. Select the delivery **Stage**, using **Unknown (strict)** if it is unknown. Select the applicable IDS from the project library or upload a new `.ids` file. Check the project gate policy before interpreting the result. If the policy requires IDS, at least one applicable IDS check must reach a verdict.
4. Select **Upload and audit**. When the job completes, select **Open findings** to see the revision's **Quality Center**. Inspect the delivery decision, its reasons and the individual findings. To check a corrected export, select **Upload revision** for the same model.

## Read the delivery verdict

| Verdict | What it means for the reviewed delivery |
| --- | --- |
| `accepted` | The evaluated delivery meets the configured gate with sufficient evidence and no findings or score comments that affect the decision. |
| `accepted_with_comments` | The evaluated delivery meets the gate, with findings, waivers or an advisory Model Health Index (MHI) score below the project minimum to review. |
| `rejected` | At least one open failure blocks acceptance under the policy. Review the blocking findings, correct the source model or delivery inputs, and audit the next revision. |
| `undecided` | The gate lacks sufficient evidence to accept the delivery. Reasons can include missing IDS evaluation, missing score, low check coverage or unresolved required checks. |

`insufficient_data` is a check outcome. One or more inputs needed for that check are missing, so it supplies neither a pass nor a fail. A missing required check can keep the delivery undecided. When shown, **Decidable after** lists affected rules and what prevented a decision, such as required data missing on a count of elements, a check that did not run successfully, or truncated evidence. Use the rule and finding details to identify what to supply or investigate, then audit again. An advisory KZ check with missing inputs still needs human review where relevant.

## Kazakhstan norm checks and known limits

The current register contains **41 norm documents**, and Axiom implements **222 of 256 checkable clauses**: 19 derived from the model and 203 confirmed by a project flag the user declares in `Axiom_KzNorm`. It runs advisory IFC-based checks, including selected accessibility and fire provisions where the model supplies the necessary evidence. A check can return pass, fail, not applicable or insufficient data. Coverage depends on the clause, building use and model data. Use the clause reference and finding evidence when reviewing an item. [README coverage and status](../../README.md), [Russian pilot scope](scope.ru.md).

The register is draft and awaits verification by a Kazakhstan specialist. The checks cover only implemented clauses and their modeled inputs. Structural design and safety, legal compliance, official Госэкспертиза conclusions, and review of DWG drawings or scanned PDFs remain outside this workflow. Manifest and acceptance-certificate SHA-256 digests verify integrity. The pilot has no electronic digital signature (ЭЦП). Machine-drafted Russian and Kazakh translations await native review. Cross-check wording against the source clause before citing it. [Russian pilot scope](scope.ru.md), [Kazakh pilot scope](scope.kk.md), [rollout status](../../README.md).

### New `Axiom_KzNorm` inputs (СП РК 3.02-109-2012 lift clauses)

Models exported before these inputs existed return `insufficient_data` for the clauses below until the author adds them to the `Axiom_KzNorm` property set:

- `FireCompartmentCount` (whole number, on `IfcBuilding`): clause 4.3.26 counts fire lifts per fire compartment; a value other than 1 stays `insufficient_data`.
- `UndergroundStoreyCount` (whole number, on `IfcBuilding`): clause 4.3.26 needs it to tell whether an underground space has several storeys; 2 or more stays `insufficient_data`.
- `LiftUse` (`passenger`, `freight` or `fire`, on `IfcTransportElement`): clause 4.4.3.3 (speed of passenger lifts in high-rise buildings, 1,6 to 7,0 м/с) applies to passenger lifts only; a lift without it stays `insufficient_data`.

### `Axiom_KzNorm` inputs added in W69

A check runs only when its first (scope) input is set; without it the element stays not evaluated. Lengths are lengths in model units.

| Clause | Element | Inputs |
| --- | --- | --- |
| СН РК 3.02-11 5.4.3.15 | `IfcDoor` | `ToiletEntrance`, `OppositeOrNearTeachingRoomEntrance` |
| СН РК 3.02-11 5.4.3.16 | `IfcSpace` | `PupilToilet`, `ToiletsInClosedCabins`, `SeparateAccessibleToiletsProvided` |
| СН РК 3.02-11 5.4.2.3 | `IfcBuilding` | `TeachingGroupCount`, `MainClassroomCount` |
| СН РК 2.02-01 5.2.4 | `IfcBuilding` | `HasTwoOrMoreEvacuationExits`, `EvacuationExitsDispersed` |
| СП РК 3.02-113 4.3.2.2 | `IfcBuildingStorey` | `AboveGroundStorey`, `StoreyHeight`, `NonstandardEquipmentHeight` |
| СП РК 3.02-107 4.2.2.18 | `IfcStairFlight` | `ClearWidth`, `WidestStoreyExitWidth` |
| СП РК 3.02-107 4.2.2.28 | `IfcDoor` | `CorridorToStairExit`, `CinemaClubTheatreOrSportsBuilding`, `EvacueeCount`, `FireResistanceDegree` (`I`, `III`, `IV`, `IIIb`, `V`, `IIIa`, `IVa`) |
| СП РК 3.02-107 4.2.2.31 | `IfcSpace` | `OpensToDeadEndCorridor`, `OccupantCapacity` |
| СП РК 3.02-107 Таблица 15 | `IfcSpace` | `AssemblyHall`, `PupilCount`, `BoardingSchool` |
| СП РК 3.02-110 4.2.4 | `IfcBuilding` | `InResidentialDevelopment`, `PedestrianAccessRadius` |
| СП РК 3.02-110 4.4.2.6 | `IfcSpace` | `GroupCellRoom` (`cloakroom`, `playroom`, `pantry`, `bedroom`, `toilet`, `other`), `PreschoolType` (`general`, `small`, `development_centre`), `ChildCount`, `NurseryGroup`, `PreschoolAgeGroup` |
| СП РК 3.06-101 4.3.4.2 | `IfcTransportElement` | `NewConstruction`, `LiftDoorOpeningWidth` |
| СН РК 2.04-01 5.2.1 | `IfcSpace` | `PermanentOccupancy`, `HasNaturalLight` |
| СП РК 2.04-104 4.1.2 | `IfcSpace` | `HasWorkplaces`, `MinWorkplaceIlluminanceLux`, `NormativeIlluminanceLux` |
| СП РК 4.01-101 4.1.8 | `IfcPipeSegment` | `YearRoundColdWater`, `RoomAirTemperatureC`, `FreezeProtection` |
| СП РК 4.02-101 7.10.16 | `IfcPipeSegment`, `IfcCableSegment` | `GasCombustibleSewageOrCableRun`, `RunsInsideOrCrossesDuct` |

## Data handling and recovery

IFC files are stored by content hash, while project metadata and check results are stored in SQLite. The default pilot keeps files, results and metadata on the host. Keep Copilot egress off. Leave `AXIOM_ALERT_WEBHOOK` unset unless your institution approves the destination for job-failure notifications. Manual bSDD dictionary downloads require outbound access. Limit access to project members and handle raw models, backups and exports under your institution's data policy. [Russian pilot scope](scope.ru.md).

Use the dedicated backup mount so archives survive loss of the application data volume. Schedule daily backups and test a restore weekly using the [operator runbook](runbook.md). For the Compose setup above, create a backup with:

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml exec -T api axiom backup "/backups/axiom-$(date +%F).tar.gz" --keep 14
```

To restore without a host `uv`, restore into an empty directory inside a one-off container (`--no-deps`, so the service stack is untouched), then run the same IFC and SQLite checks that `scripts/restore_drill.sh` runs. Replace the archive name with a real file under `/backups`:

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.tls.yml run --rm --no-deps api sh -ec '
  d=$(mktemp -d)
  axiom restore /backups/axiom-2026-12-22.tar.gz --data-dir "$d"
  AXIOM_DATA_DIR="$d" AXIOM_DB_URL="sqlite:///$d/axiom.db" axiom store-check --full
  python -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); result=c.execute(\"PRAGMA integrity_check\").fetchone(); print(result, c.execute(\"SELECT COUNT(*) FROM projects\").fetchone()); sys.exit(result != (\"ok\",))" "$d/axiom.db"'
```

Expect `('ok',) (N,)`. Restoring over the live `/data` volume needs the stack stopped and an empty target; follow the [operator runbook](runbook.md).

## Export findings and reports

In the revision's **Quality Center**, open **Export report**. Choose **Printable HTML** for review or printing, **Findings CSV (Excel)** or **Findings XLSX (Excel)** for tabular review, or **JSON** for processing. For coordination, choose the BCF version your receiving tool supports. The menu includes BCF 3.0, BCF 2.1 and grouped BCF 2.1 (one issue per rule). Open the BCF against the same model revision in the receiving tool. [Revit workflow](../revit.md).

CSV uses a comma delimiter and a UTF-8 BOM. Russian-locale Excel expects `;`, so the columns may land in one cell: use the XLSX export, or import the CSV through Data > From Text with a comma delimiter. The CSV header is line 1 and always uses the English machine names (`global_id` ... `concept`, `basis`, `disclaimer`), whatever the report language; every row is one finding and carries the pre-check disclaimer in its `disclaimer` column, so `csv.DictReader` and pandas read it without a footer row. The draft expertise submission ZIP (`/audits/{id}/submission`, CLI `submission`) now defaults to Russian when `lang` is omitted; `lang=en` still gives English.

The XLSX export has a Disclaimer sheet first and localized column headers (ru/kk) in Findings; its columns keep their order: A-R as in the CSV, S `status_label`, T `basis`.

For scripted use, each menu entry is `POST /api/v1/audits/{id}/reports?format=<value>`:

| Menu entry | `format` |
|---|---|
| Printable HTML | `html` |
| Findings CSV (Excel) | `csv` |
| Findings XLSX (Excel) | `xlsx` |
| BCF 3.0 issues (Revit, Solibri, BIMcollab) | `bcf` |
| BCF 2.1 for Revit add-ins and Autodesk Construction Cloud | `bcf21` |
| BCF 2.1, one issue per rule (large models, Archicad) | `bcf21-grouped` |
| JSON | `json` |

## Report a problem

For an operational failure, record the Axiom version or checkout revision, project/model/revision IDs as appropriate, the job ID if available, the timestamp, IFC schema and file size, the steps to reproduce, and the exact error. For a disputed finding, include the rule ID, clause reference, delivery stage, IDS used, expected result and a redacted excerpt of the evidence. Check **Decidable after** for missing-input details you can include.

For general bugs, use the repository's issue tracker with a non-sensitive reproduction. Use your institution's approved private channel for client material and keep credentials, project files and unredacted reports out of public issues. Report security vulnerabilities privately using the repository's Security tab. [Contributing](../../CONTRIBUTING.md), [security reporting](../../SECURITY.md).
