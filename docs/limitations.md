# Axiom BIM — Limitations and Scope

This document records the intentional design boundaries, known trade-offs, and out-of-scope capabilities for Axiom BIM v1.

---

## 1. Model Health Index (MHI) is NOT a Safety Rating

- **Information Deficiency vs Structural Integrity:**
  MHI measures information completeness, schema conformance, property presence, and metadata compliance. A low score or a rule violation indicates missing or non-compliant data (an *information deficiency*). It does **not** evaluate structural capacity, load-bearing adequacy, code compliance, fire-resistance calculations, or physical safety.
- **No Structural Judgments:**
  Axiom BIM never reports that a building or element is "safe", "structurally sound", "unsafe", or "will collapse".
  The separate beam check covers one simply supported `IfcBeam` under uniform load and is labeled
  **Not for design — unverified analysis**. It can read span, section area, strong-axis inertia and Young's modulus
  from supported IFC geometry and material properties when the inputs and units are available. User-entered E and I
  take precedence. Self-weight can be offered from IFC section area and density, but applying it requires an
  explicit selection after confirming the support idealization. Missing required inputs yield `insufficient_data`.
- **Delivery Gate Scope**
  At `concept` and `design`, the gate treats eligible IFC EXPRESS where-rule findings as report-only. An unset stage,
  `working` and `as_built` retain the normal blocking policy, as do schema-layer failures and duplicate GlobalIds
  (`IfcRoot.UR1`) at every stage. The MHI calculation is unchanged. A score below the policy minimum can still
  reject a delivery, and unresolved required checks prevent acceptance. Stage-specific MHI defaults and further
  schema and waiver changes still await [owner decisions](archive/p20/c2-corpus.md).

---

## 2. Element Identity & Matching

- **Element matching** uses IFC GlobalIds and suggests likely matches for re-exported elements. A project editor must confirm a suggestion before a rerun of the same revision pair applies it.
- **De-duplication Scope:**
  `GEO-002` flags duplicate GlobalIds across extracted elements and the spatial structure of a revision. Evidence
  includes the shared ID, names, IFC classes and element STEP IDs. Duplicate element IDs in either snapshot are
  listed as uncertain and excluded from the revision diff.

---

## 3. Geometry Checks & Engine Scope

- **Representation Inspection:**
  Geometry and spatial rules check for a body representation (`GEO-001`), placement outliers (`GEO-003`), spatial
  containment (`SPA-001`), and unique storey names and elevations (`SPA-002`).
- **Hard and Clearance Clashes, Between Models:**
  Clash runs use IFC world coordinates and compare the latest revisions of distinct models in one project. They
  check all model pairs by default or a selected subset. Hard clashes must exceed the tolerance (default 10 mm).
  Clearance runs report gaps below a threshold of up to 500 mm, with touching and intersecting pairs at gap 0.
  Configurable ignore rules match exact IFC classes or a wildcard in both modes. By default, pairs involving
  `IfcCovering` or `IfcFurnishingElement` are ignored. Runs count ignored hits and tessellation failures and list
  details for up to 200 skipped elements.
  The engine can miss coincident solids, and penetration depth depends on tessellation (`benchmarks/RESULTS-clash.md`).
- **Clash Triage**
  Results can be grouped by element, storey or IFC class pair and filtered by status. The preceding completed run
  of the same mode determines `new` and `active`. The only manual status, `approved`, persists across runs until
  cleared. A clash present in the baseline and absent from the current run is `resolved` in the comparison. The
  web app shows comparison counts only when it can verify that the runs used the same settings.
- **Georeferencing and Federated View**
  Incompatible `IfcMapConversion` values block the affected clash run and the latest-revision project 3D view.
  Differing `IfcSite` locations or a missing reference alongside a known one produce a coordination warning (D-58).
  The Coordination panel shows position and available rotation offsets for comparable map conversions in the same
  CRS, or horizontal distances between comparable `IfcSite` locations. These offsets are diagnostic. The project
  viewer preserves relative IFC placements and offers a resettable section box. Opening a clash uses the two
  revisions recorded in that result and highlights both elements where geometry is available. Any georeference
  warning or failure shown for the latest revisions is advisory when opening a saved clash.
- **Quantity Methods:**
  Quantities are distinguished between:
  - `qto`: Read from explicit IFC quantity sets. Additive values are summed and dimensions such as thickness are
    shown as ranges.
  - `geometry`: Volumes measured from IfcOpenShell tessellation when a geometry pass is available.

  The quantity report shows declared and measured volumes separately with their methods and units. It takes areas
  from explicit quantities.

---

## 4. Local & Small-Team Deployment

- **Authentication Is Opt-In:**
  By default (`AXIOM_AUTH=off`) the API runs single-user without authentication and refuses to start if
  `AXIOM_ALLOWED_HOSTS` names a host outside the default list. With `AXIOM_AUTH=on`, users can sign in with a name
  and password. Protected API routes require a bearer token from a sign-in session or a personal API token. Sign-in
  and invite preview are public, and a new user can accept an invite without an existing session. Project roles
  (viewer, editor, owner) apply. The API accepts only `Host` names in `AXIOM_ALLOWED_HOSTS` (default
  `localhost,127.0.0.1,::1,testserver`) and rejects writes with an `Origin` hostname outside that list. To reach it
  over a LAN, enable authentication and add the LAN hostname. On an untrusted network, put it behind a TLS reverse proxy.
- **Team Access**
  Project owners manage member roles and removals, create or revoke single-use invite links that they share manually,
  and read the project audit log. Operators export the full log (`axiom user export-log`, JSONL or CSV, optional
  `--project` and `--since`) for retention outside Axiom; entries are not signed or hash-chained. Invites expire after seven days. A project must retain at least one owner. Users
  can create and revoke their own personal API tokens for scripts. SSO and general per-user API rate limiting are
  out of scope. Failed sign-ins and failed current password checks share a process-local throttle with limits of
  five per user name and 20 per client IP within 15 minutes. The copilot has its own process-local cap of one
  question at a time and 10 per minute.
- **Reading Uploaded Files In A Child Process:**
  Parsing an uploaded file runs in a child process with the job time and memory limits (`AXIOM_JOB_TIMEOUT_S`,
  capped at 120 s for interactive reads; `AXIOM_JOB_MEM_MB`; macOS does not enforce the memory limit). This isolates crashes and hangs. It is **not a
  security sandbox**: the child runs as the same OS user with the same file system and network access, and only its
  environment is reduced. At most two interactive reads run at once; further requests get 503 with `Retry-After`.
- **SQLite Single-Writer Concurrency:**
  Data persistence uses SQLite with SQLAlchemy Core and write-ahead logging (WAL), with one writer at a time.
  Background jobs use a local subprocess queue. The workload benchmark measured one upload writer and up to 16
  concurrent readers with 0 lock errors (D-57). Deployment is limited to one machine.
