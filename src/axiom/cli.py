"""Command-line entry point. Commands call library/services functions; no logic lives here."""

import csv
import json
import logging
import time
from collections import Counter
from dataclasses import asdict
from datetime import date, datetime
from enum import StrEnum
from functools import partial
from pathlib import Path

import ifcopenshell
import typer
from rich.console import Console
from rich.table import Table
from sqlalchemy import Engine

from axiom import __version__
from axiom.auth import Role
from axiom.backup import backup, restore, rotate_backups
from axiom.batch import run_batch
from axiom.bsdd import cache_filename, fetch_dictionary
from axiom.config import load_settings
from axiom.csv_safe import csv_safe
from axiom.digest import to_markdown
from axiom.extract import extract, profile
from axiom.findings import CheckStatus
from axiom.ids import ids_version_mismatch
from axiom.passport import read_passport
from axiom.preflight import check_bind, check_pilot
from axiom.repo.db import get_engine, migrate
from axiom.repo.tables import audit_log
from axiom.rooms import check_programme, read_programme
from axiom.score import MhiResult
from axiom.services import (
    audits,
    browse,
    comparisons,
    digest,
    projects,
    quantities,
    reports,
    revisions,
    submissions,
)
from axiom.services import auth as auth_service
from axiom.services import gate as gate_service
from axiom.services.comparisons import ComparisonResult
from axiom.services.store_check import check_store
from axiom.tep import PENDING_SOURCE, measure_tep

app = typer.Typer(no_args_is_help=True, add_completion=False)
user_app = typer.Typer(no_args_is_help=True, help="Manage users, API tokens and project access.")
app.add_typer(user_app, name="user")
STATUSES = [s.value for s in CheckStatus]
TOP_RULES = 10
ExistingFile = typer.Argument(..., exists=True, dir_okay=False, readable=True)
GeometryOption = typer.Option(False, "--geometry", help="Also compute volumes from geometry (slower).")
IdsOption = typer.Option(
    None, "--ids", exists=True, dir_okay=False, readable=True, help="Also check this IDS file."
)


@app.callback()
def _root(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    """Axiom BIM: validate, score and compare IFC models."""
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING, format="%(levelname)s %(message)s"
    )


def _user_engine() -> Engine:
    engine = get_engine(load_settings().db_url)
    migrate(engine)
    return engine


def _user_id(engine: Engine, name: str) -> int:
    user_id = auth_service.user_id_for_name(engine, name)
    if user_id is None:
        typer.echo(f"Error: no such user: {name}", err=True)
        raise typer.Exit(1)
    return user_id


def _project_id(engine: Engine, name: str) -> int:
    project_id = auth_service.project_id_for_name(engine, name)
    if project_id is None:
        raise typer.BadParameter("Project not found", param_hint="PROJECT")
    return project_id


@user_app.command("add")
def user_add(name: str) -> None:
    """Create a user and print their ID."""
    engine = _user_engine()
    try:
        typer.echo(auth_service.create_user(engine, name))
    except ValueError as error:
        if "already exists" not in str(error):
            raise typer.BadParameter(str(error), param_hint="NAME") from error
        typer.echo(f"Error: user {name} already exists", err=True)
        raise typer.Exit(1) from error


@user_app.command("token")
def user_token(name: str, label: str | None = typer.Option(None, "--label")) -> None:
    """Issue a bearer token and print it once."""
    engine = _user_engine()
    typer.echo(
        auth_service.issue_token(
            engine, _user_id(engine, name), label, max_days=load_settings().token_max_days
        )
    )


@user_app.command("passwd")
def user_passwd(name: str) -> None:
    """Set a user's password and revoke their sessions."""
    engine = _user_engine()
    user_id = _user_id(engine, name)
    password = typer.prompt("Password", hide_input=True, confirmation_prompt=True)
    try:
        auth_service.set_password(engine, user_id, name, password)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint="password") from error


@user_app.command("revoke")
def user_revoke(token_id: int) -> None:
    """Revoke an API token by ID."""
    auth_service.revoke_token(_user_engine(), token_id)


@user_app.command("member")
def user_member(project: str, name: str, role: Role) -> None:
    """Set a user's role in a named project."""
    engine = _user_engine()
    auth_service.set_member(engine, _project_id(engine, project), _user_id(engine, name), role)


@user_app.command("log")
def user_log(project: str | None = typer.Option(None, "--project")) -> None:
    """Print recent audit entries as JSON."""
    engine = _user_engine()
    project_id = _project_id(engine, project) if project is not None else None
    typer.echo(json.dumps(auth_service.list_audit_log(engine, project_id), default=str, indent=2))


class _LogFormat(StrEnum):
    JSONL = "jsonl"
    CSV = "csv"


@user_app.command("export-log")
def user_export_log(
    out: Path = typer.Option(..., "-o", "--out", help="Write the audit log here."),
    project: str | None = typer.Option(None, "--project"),
    since: datetime | None = typer.Option(None, "--since", formats=["%Y-%m-%d"], help="UTC date, inclusive."),
    fmt: _LogFormat = typer.Option(_LogFormat.JSONL, "--format"),
) -> None:
    """Export every audit entry, oldest first, for retention outside Axiom."""
    engine = _user_engine()
    project_id = _project_id(engine, project) if project is not None else None
    rows = auth_service.export_audit_log(engine, project_id, since)
    with out.open("w", newline="", encoding="utf-8") as handle:
        if fmt is _LogFormat.CSV:
            writer = csv.DictWriter(handle, fieldnames=list(audit_log.c.keys()))
            writer.writeheader()
            writer.writerows({k: csv_safe(v) for k, v in row.items()} for row in rows)
        else:
            handle.writelines(json.dumps(row, default=str) + "\n" for row in rows)
    typer.echo(f"{len(rows)} entries written to {out}")


@app.command()
def serve(
    host: str = typer.Option(
        "127.0.0.1", envvar="AXIOM_HOST", help="Bind address; keep local unless behind a proxy."
    ),
    port: int = typer.Option(8000),
) -> None:
    """Run the HTTP API (docs at /docs) with the background job runner."""
    import uvicorn  # noqa: PLC0415  (server deps load only for this command)

    from axiom.api import create_app  # noqa: PLC0415

    settings = load_settings()
    if failures := check_bind(settings, host):
        for failure in failures:
            typer.echo(failure, err=True)
        raise typer.Exit(1)
    if settings.auth and not settings.trusted_proxies:
        typer.echo(
            "warning: AXIOM_TRUSTED_PROXIES is unset; behind a reverse proxy all users share one sign-in "
            "throttle budget (the proxy IP).",
            err=True,
        )
    uvicorn.run(create_app(settings), host=host, port=port)


@app.command()
def doctor(
    host: str = typer.Option(
        "127.0.0.1", envvar="AXIOM_HOST", help="Bind address planned for the API server."
    ),
    backup_dir: Path | None = typer.Option(
        None, help="Backup destination directory (default: <data dir>/backups)."
    ),
) -> None:
    """Check if the configuration is ready for a pilot deployment."""
    settings = load_settings()
    failures = check_pilot(
        settings, host, backup_dir if backup_dir is not None else settings.data_dir / "backups"
    )
    if failures:
        for failure in failures:
            typer.echo(failure, err=True)
        raise typer.Exit(1)
    typer.echo("Pilot preflight passed.")


@app.command()
def version() -> None:
    """Print the Axiom engine version."""
    typer.echo(__version__)


@app.command("cad-to-ifc")
def cad_to_ifc(
    source: Path = typer.Argument(..., exists=True, dir_okay=False, help="DXF floor plan."),
    out: Path = typer.Argument(..., dir_okay=False, help="IFC file to write."),
    unit_scale: float | None = typer.Option(None, "--unit-scale", help="Metres per drawing unit."),
) -> None:
    """Derive a concept IFC (walls, rooms) from a 2D DXF plan."""
    from axiom.authoring import AuthoringError  # noqa: PLC0415
    from axiom.cad.dxf_plan import CadPlanError, read_dxf_levels  # noqa: PLC0415
    from axiom.cad.to_ifc import levels_to_ifc  # noqa: PLC0415

    try:
        plans = read_dxf_levels(source, unit_scale)
        model = levels_to_ifc(plans, source.stem)
    except (CadPlanError, AuthoringError) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from exc
    model.write(str(out))
    walls, rooms = sum(len(p.walls) for p in plans), sum(len(p.spaces) for p in plans)
    typer.echo(f"{len(plans)} storey(s), {walls} walls, {rooms} rooms -> {out}")
    for warning in dict.fromkeys(w for p in plans for w in p.warnings):
        typer.echo(f"warning: {warning}", err=True)


@app.command("naming")
def naming(
    name: str,
    profile: Path | None = typer.Option(
        None, "--profile", exists=True, dir_okay=False, help="Naming profile YAML."
    ),
) -> None:
    """Check a file or model name against an ISO 19650 container ID profile (default: CDBB NA guidance)."""
    from axiom.standards import standards_root  # noqa: PLC0415 - keep CLI start-up light
    from axiom.standards.naming import check_container_id, load_profile  # noqa: PLC0415

    prof = load_profile(profile or standards_root() / "iso19650" / "uk-na-guidance.yaml")
    results = check_container_id(name, prof)
    for r in results:
        typer.echo(f"{r.status:<8} {r.field:<14} {r.value or '':<8} {r.message}")
    if any(r.status == "fail" for r in results):
        raise typer.Exit(1)


@app.command("backup")
def backup_command(
    out: Path,
    keep: int | None = typer.Option(
        None, "--keep", min=1, help="Keep only the N newest *.tar.gz archives in the output directory."
    ),
) -> None:
    """Back up the SQLite database and stored files to OUT.tar.gz."""
    try:
        backup(load_settings(), out)
        if keep is not None:
            rotate_backups(out.parent, keep)
    except (ValueError, OSError) as error:
        raise typer.BadParameter(str(error), param_hint="OUT") from error


@app.command("bsdd-cache")
def bsdd_cache(
    dictionary_uri: str,
    out: Path | None = typer.Option(None, "--out", dir_okay=False, help="Override the cache path."),
) -> None:
    """Download bSDD classification codes for offline audits."""
    path = out or load_settings().data_dir / "bsdd" / cache_filename(dictionary_uri)
    try:
        fetch_dictionary(dictionary_uri, path)
    except (ValueError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    typer.echo(f"bSDD cache written to {path}")


@app.command("restore")
def restore_command(archive: Path = ExistingFile, data_dir: Path = typer.Option(..., "--data-dir")) -> None:
    """Verify and restore a backup into an empty data directory."""
    try:
        restore(archive, data_dir)
    except (ValueError, OSError) as error:
        raise typer.BadParameter(str(error)) from error


@app.command("store-check")
def store_check_command(
    full: bool = typer.Option(False, "--full", help="Rehash the stored IFC files."),
    as_json: bool = typer.Option(False, "--json", help="Output the check result as JSON."),
) -> None:
    """Check that the IFC files referenced by revisions are intact."""
    settings = load_settings()
    engine = get_engine(settings.db_url)
    try:
        result = check_store(engine, settings.files_dir, full=full)
    finally:
        engine.dispose()
    if as_json:
        typer.echo(json.dumps(result))
    else:
        typer.echo(f"Checked {result['checked']} IFC file(s)")
        for status in ("missing", "corrupt"):
            for digest in result[status]:
                typer.echo(f"{status}: {digest}.ifc")
    if result["missing"] or result["corrupt"]:
        raise typer.Exit(1)


@app.command()
def inspect(path: Path = ExistingFile, as_json: bool = typer.Option(False, "--json")) -> None:
    """Extract an IFC file and print its metadata and data-completeness profile."""
    start = time.perf_counter()
    try:
        snap = extract(path)
    except ValueError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from error
    prof = profile(snap)
    elapsed = time.perf_counter() - start
    if as_json:
        typer.echo(
            json.dumps(
                {"meta": snap.meta.model_dump(mode="json"), "profile": prof, "seconds": round(elapsed, 3)},
                indent=2,
            )
        )
        return
    m = snap.meta
    typer.echo(f"{path.name}  {m.schema_name}  {m.authoring_app or '-'}  project={m.project_name or '-'}")
    typer.echo(f"length unit x{m.length_scale:g} -> m  sha256 {m.file_sha256[:12]}  {m.file_size:,} bytes")
    typer.echo(f"{prof['total_elements']} elements  completeness {prof['completeness']}  ({elapsed:.2f}s)")
    typer.echo(
        f"{'class':<28}{'n':>6}  "
        + "  ".join(f"{k:>11}" for k in ("name", "psets", "material", "geometry", "containment"))
    )
    for cls, c in prof["by_class"].items():
        cells = "  ".join(f"{'-' if v is None else v:>11}" for v in c["missing"].values())
        typer.echo(f"{cls:<28}{c['count']:>6}  {cells}")


def _audit_report(result) -> dict:
    return {
        "mhi": asdict(result.mhi),
        "reproducibility": result.reproducibility,
        "counts": result.counts,
        "findings": [f.model_dump(mode="json") for f in result.findings],
    }


def _batch_file(
    path: Path,
    report: Path,
    *,
    stage: gate_service.DeliveryStage,
    project: str,
    ids: Path | None,
    geometry: bool,
) -> str:
    engine, model_id = _open(project, path.stem)
    _, result = _ingest_and_audit(engine, model_id, path, ids, geometry, stage=stage)
    gate = gate_service.audit_gate(engine, result.audit_run_id)
    report.write_text(json.dumps({**_audit_report(result), "gate": gate}, indent=2), encoding="utf-8")
    return gate["decision"]


@app.command()
def batch(
    folder: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
    *,
    stage: gate_service.DeliveryStage = typer.Option(...),
    out: Path = typer.Option(..., "--out", "-o", file_okay=False),
    project: str = typer.Option("local"),
    ids: Path | None = IdsOption,
    geometry: bool = GeometryOption,
) -> None:
    """Audit each IFC in a folder and write JSON reports and JSON/CSV summaries."""
    worker = partial(_batch_file, stage=stage, project=project, ids=ids, geometry=geometry)
    try:
        raise typer.Exit(run_batch(folder, out, worker))
    except OSError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(3) from exc


@app.command()
def audit(
    path: Path = ExistingFile,
    *,
    stage: gate_service.DeliveryStage = typer.Option(
        ..., help="Delivery stage. Choose unknown for strict validation."
    ),
    project: str = typer.Option("local", help="Project to file the model under."),
    model: str | None = typer.Option(None, help="Model name; defaults to the file stem."),
    json_out: Path | None = typer.Option(None, "--json", help="Write the full JSON report here."),
    ids: Path | None = IdsOption,
    geometry: bool = GeometryOption,
    gate: bool = typer.Option(False, "--gate", help="Exit 1 unless the delivery would be accepted."),
    findings: bool = typer.Option(False, "--findings", help="Print the full rule table and every finding."),
) -> None:
    """Ingest (if new) and audit an IFC file with the built-in rules (and an IDS file, if given)."""
    engine, model_id = _open(project, model or path.stem)
    ingested, result = _ingest_and_audit(engine, model_id, path, ids, geometry, stage=stage)
    typer.echo(
        f"revision {ingested.seq} ({'new' if ingested.created else 'already ingested'})  "
        f"audit #{result.audit_run_id}  ruleset {result.reproducibility['ruleset_version']}"
    )
    if findings:
        _print_findings_table(result)
    else:
        _print_audit_summary(result)
    if ids and (notice := ids_version_mismatch(path, ids)):
        typer.echo(f"IDS: {notice}")
    _print_mhi(result.mhi)
    if (cmp := comparisons.compare_with_previous(engine, ingested.revision_id)) is not None:
        _print_comparison(engine, cmp, events=False)
    if json_out:
        report = _audit_report(result)
        json_out.write_text(json.dumps(report, indent=2))
        typer.echo(f"report written to {json_out}")
    decision = gate_service.audit_gate(engine, result.audit_run_id)
    reasons = [r["code"] + (f"={r['n']}" if "n" in r else "") for r in decision["reasons"]]
    typer.echo(f"delivery decision: {decision['decision']}" + (f" ({', '.join(reasons)})" if reasons else ""))
    if gate and not decision["decision"].startswith("accepted"):
        raise typer.Exit(1)


def _print_findings_table(result) -> None:
    width = max(9, *(len(k) + 1 for k in result.counts))
    col = max(15, *(len(s) + 1 for s in STATUSES))
    typer.echo(f"{'rule':<{width}}" + "".join(f"{s:>{col}}" for s in STATUSES))
    for rule_id, counts in result.counts.items():
        typer.echo(f"{rule_id:<{width}}" + "".join(f"{counts.get(s, 0):>{col}}" for s in STATUSES))
    for f in result.findings:
        typer.echo(f"  {f.severity:<8} {f.rule_id}  {f.element_name or f.global_id or '-':<16} {f.message}")
        if f.expected or f.actual:
            typer.echo(f"           expected: {f.expected or '-'}  |  actual: {f.actual or '-'}")


def _print_audit_summary(result) -> None:
    by_rule = Counter(f.rule_id for f in result.findings)
    by_severity = Counter(f.severity for f in result.findings)
    typer.echo(
        f"findings: {len(result.findings)} ({', '.join(f'{n} {s}' for s, n in by_severity.most_common())})  "
        f"rules: {len(result.counts)}"
    )
    if by_rule:
        typer.echo(f"top rules by open findings (showing {min(TOP_RULES, len(by_rule))} of {len(by_rule)}):")
        for rule_id, n in by_rule.most_common(TOP_RULES):
            typer.echo(f"  {rule_id:<24}{n:>6}")
        typer.echo("run with --findings for every finding")


@app.command()
def compare(
    paths: list[Path] = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    project: str = typer.Option("local", help="Project to file the model under."),
    model: str | None = typer.Option(None, help="Model name; defaults to the first file's stem."),
    ids: Path | None = IdsOption,
    json_out: Path | None = typer.Option(None, "--json", help="Write the comparisons as JSON here."),
) -> None:
    """Audit two or more revisions of one model (in order) and compare each with the one before."""
    if len(paths) < 2:
        typer.echo("error: compare needs at least two IFC files", err=True)
        raise typer.Exit(2)
    engine, model_id = _open(project, model or paths[0].stem)
    revs = [_ingest_and_audit(engine, model_id, p, ids)[0].revision_id for p in paths]
    results = [comparisons.compare(engine, a, b) for a, b in zip(revs, revs[1:], strict=False)]
    for r in results:
        _print_comparison(engine, r, events=True)
    if json_out:
        json_out.write_text(json.dumps([_comparison_json(r) for r in results], indent=2, default=str))
        typer.echo(f"report written to {json_out}")


@app.command()
def report(
    audit_id: int = typer.Argument(..., help="Audit number, as printed by `axiom audit`."),
    fmt: str = typer.Option(
        "json",
        "--format",
        help="json | csv | xlsx | html | bcf (3.0) | bcf21 (2.1) | bcf21-grouped (2.1, one topic per rule); "
        "XLSX and BCF need --out.",
    ),
    comparison: int | None = typer.Option(None, help="Comparison to include; default: the latest one."),
    out: Path | None = typer.Option(None, "--out", help="Write here instead of stdout."),
) -> None:
    """Render a stored audit as a report (no re-processing of the IFC file)."""
    engine = get_engine(load_settings().db_url)
    migrate(engine)
    try:
        detail_cap = None if fmt in ("csv", "xlsx", "bcf21-grouped") else reports.DETAIL_CAP
        audit = reports.build(
            engine, audit_id, comparison, detail_cap=detail_cap, precheck_lang="en" if fmt == "html" else None
        )
        body = reports.render(audit, fmt)
    except (LookupError, ValueError) as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from e
    if isinstance(body, bytes):
        if out is None:
            extension = "xlsx" if fmt == "xlsx" else "bcf"
            typer.echo(f"error: {fmt.upper()} requires --out FILE.{extension}", err=True)
            raise typer.Exit(2)
        out.write_bytes(body)
    elif out is None:
        typer.echo(body)
        return
    else:
        out.write_text(body, encoding="utf-8")
    typer.echo(f"report written to {out}")


@app.command()
def submission(
    audit_id: int = typer.Argument(..., help="Audit number, as printed by `axiom audit`."),
    out: Path = typer.Option(..., "--out", help="Write the draft submission ZIP here."),
) -> None:
    """Export the draft Kazakhstan expertise package for a stored audit."""
    settings = load_settings()
    engine = get_engine(settings.db_url)
    migrate(engine)
    try:
        if out.resolve().is_relative_to(settings.files_dir.resolve()):
            raise typer.BadParameter(
                "output must be outside the stored IFC and IDS directory", param_hint="--out"
            )
        out.write_bytes(submissions.build(engine, settings.files_dir, audit_id))
    except (LookupError, OSError, submissions.SubmissionUnavailable) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"submission written to {out}")


class _CobieFormat(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"


@app.command()
def cobie(
    path: Path = ExistingFile,
    out: Path = typer.Option(..., "-o", "--out", help="Write the COBie archive or workbook here."),
    fmt: _CobieFormat = typer.Option(_CobieFormat.CSV, "--format"),
) -> None:
    """Export COBie 2.4 tables and show required-cell counts."""
    from axiom.report.cobie import export_cobie  # noqa: PLC0415

    try:
        if out.exists() and out.samefile(path):
            raise typer.BadParameter("output must differ from the IFC input", param_hint="--out")
        body, summary = export_cobie(path, format=fmt.value)
        out.write_bytes(body)
    except (OSError, RuntimeError, ValueError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from error
    typer.echo(f"{'Sheet':<12} {'Rows':>8}  Missing required cells")
    for sheet, counts in summary.items():
        empty = "  empty, COBie requires a row" if counts["required_sheet_empty"] else ""
        typer.echo(f"{sheet:<12} {counts['rows']:>8}  {counts['missing_required_cells']:>22}{empty}")


@app.command()
def passport(path: Path = ExistingFile) -> None:
    """Print the IFC model passport and Axiom's geometric ТЭП as JSON."""
    try:
        model = ifcopenshell.open(path, format=".ifc")
        data = {
            "passport": asdict(read_passport(model)),
            "tep": [asdict(item) for item in measure_tep(model)],
            "pending_source": PENDING_SOURCE,
        }
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, RuntimeError, ValueError, OverflowError, ifcopenshell.Error) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from error


@app.command()
def rooms(
    path: Path = ExistingFile,
    *,
    programme: Path = typer.Option(..., "--programme", exists=True, dir_okay=False, readable=True),
    as_json: bool = typer.Option(False, "--json", help="Print the programme results as JSON."),
) -> None:
    """Check IFC space counts and floor areas against a CSV room programme."""
    try:
        rows = read_programme(programme)
        model = ifcopenshell.open(path, format=".ifc")
        results = check_programme(model, rows)
    except (OSError, RuntimeError, ValueError, OverflowError, ifcopenshell.Error) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from error

    if as_json:
        typer.echo(json.dumps([asdict(result) for result in results], indent=2))
    else:
        table = Table("Match", "Count", "Area (m²)")
        table.add_column("Status", no_wrap=True)
        table.add_column("GlobalIds", overflow="fold")
        for result in results:
            count_min, count_max, area_min, area_max = (
                "—" if bound is None else format(bound, "g")
                for bound in (result.count_min, result.count_max, result.area_min_m2, result.area_max_m2)
            )
            area = "—" if result.area_m2 is None else f"{result.area_m2:.2f}"
            table.add_row(
                result.match,
                f"{result.count} [{count_min}…{count_max}]",
                f"{area} [{area_min}…{area_max}]",
                result.status,
                "\n".join(result.global_ids),
            )
        Console(markup=False).print(table)
    if any(result.status != "pass" for result in results):
        raise typer.Exit(1)


@app.command(name="quantities")
def quantities_cmd(
    path: Path = ExistingFile,
    *,
    by: str = typer.Option("class", help="Group by class | storey | material | classification."),
    geometry: bool = GeometryOption,
    include_suspect: bool = typer.Option(
        False, "--include-suspect", help="Include suspect values in totals."
    ),
    against: Path | None = typer.Option(
        None, exists=True, dir_okay=False, readable=True, help="Earlier revision: also print totals delta."
    ),
    project: str = typer.Option("local"),
    model: str | None = typer.Option(None, help="Model name; defaults to the file stem."),
    json_out: Path | None = typer.Option(None, "--json", help="Write rows (and delta) as JSON here."),
) -> None:
    """Quantity totals and ranges per group from Qto sets (and geometry, if asked)."""
    engine, model_id = _open(project, model or path.stem)
    files_dir = load_settings().files_dir
    head = revisions.ingest(engine, model_id, path, files_dir=files_dir).revision_id
    base = revisions.ingest(engine, model_id, against, files_dir=files_dir).revision_id if against else None
    try:
        options = {"geometry": geometry, "files_dir": files_dir, "include_suspect": include_suspect}
        rows = quantities.report(engine, head, by, **options)
        delta = quantities.delta(engine, base, head, by, **options) if base else ()
    except ValueError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from e
    if not geometry and not any(r.method == "qto" for r in rows):
        typer.echo("no Qto sets in model; rerun with --geometry")
    else:
        _print_quantities(rows, {(d.group, d.qto, d.quantity, d.method): d for d in delta})
    if json_out:
        report = {"rows": [asdict(r) for r in rows], "delta": [asdict(d) for d in delta]}
        json_out.write_text(json.dumps(report, indent=2))
        typer.echo(f"report written to {json_out}")


@app.command(name="digest")
def digest_cmd(
    project: str = typer.Option(..., help="Project name."),
    out: Path | None = typer.Option(None, "--out", help="Write the Markdown here instead of stdout."),
) -> None:
    """Open issues per assignee, overdue first, as Markdown for email or a chat (run it from cron)."""
    engine = get_engine(load_settings().db_url)
    migrate(engine)
    pid = next((p["id"] for p in browse.list_projects(engine) if p["name"] == project), None)
    if pid is None:
        typer.echo(f"error: no project named {project!r}", err=True)
        raise typer.Exit(2)
    md = to_markdown(digest.project_digest(engine, pid, date.today()))
    if out:
        out.write_text(md, encoding="utf-8")
        typer.echo(f"digest written to {out}")
    else:
        typer.echo(md, nl=False)


def _print_quantities(rows, delta: dict) -> None:
    typer.echo(
        f"{'group':<22} {'quantity':<42} {'method':<10}{'value':>14} {'unit':<5}{'n':>5}{'missing':>8}  delta"
    )
    for r in rows:
        d = delta.get((r.group, r.qto, r.quantity, r.method))
        change = "" if d is None or d.old == d.new else f"{(d.new or 0) - (d.old or 0):+.4g}"
        name = f"{'! ' if r.suspect else ''}{r.qto}.{r.quantity}"
        value = "—"
        if r.total is not None:
            value = f"{r.total:.4f}"
        elif r.min is not None and r.max is not None:
            value = f"{r.min:.4f}" if r.min == r.max else f"{r.min:.4f}–{r.max:.4f}"
        typer.echo(
            f"{r.group:<22} {name:<42} {r.method:<10}{value:>14} {r.unit or '-':<5}"
            f"{r.count:>5}{len(r.missing):>8}  {change}"
        )
        if r.suspect_reason:
            typer.echo(f"  ! {r.suspect_reason}")
        if r.assumption:
            typer.echo(f"    {r.assumption}")


def _open(project: str, model: str):
    settings = load_settings()
    engine = get_engine(settings.db_url)
    migrate(engine)
    return engine, projects.ensure_model(engine, project, model)


def _ingest_and_audit(
    engine,
    model_id: int,
    path: Path,
    ids: Path | None,
    geometry: bool = False,
    *,
    stage: gate_service.DeliveryStage | None = None,
):
    files_dir = load_settings().files_dir
    try:
        ingested = revisions.ingest(engine, model_id, path, files_dir=files_dir)
        return ingested, audits.run_audit(
            engine,
            ingested.revision_id,
            ids_path=ids,
            files_dir=files_dir,
            geometry=geometry,
            delivery_stage=stage,
        )
    except ValueError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from e


def _print_comparison(engine, r: ComparisonResult, *, events: bool) -> None:
    base, head = (
        revisions.revision_seq(engine, r.base_revision_id),
        revisions.revision_seq(engine, r.head_revision_id),
    )
    s, m = r.summary, r.summary["mhi"]
    delta = "-" if m["delta"] is None else f"{m['delta']:+.1f}"
    label = f"revision {base} -> {head}" if events else f"vs revision {base}:"
    changes = ", ".join(f"{k} {v}" for k, v in sorted(s["changes"].items())) or "no element changes"
    mhi = f"{_fmt(m['base'], '.1f').strip()} -> {_fmt(m['head'], '.1f').strip()} ({delta})"
    typer.echo(f"{label}  {changes}  |  MHI {mhi}")
    counts = {"resolved": 0} | s["events"] if s["events"].get("withdrawn") else s["events"]
    typer.echo("  events: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for flag, text in (("ids_mismatch", "IDS file differs"), ("ruleset_mismatch", "rule set differs")):
        if s[flag]:
            typer.echo(f"  warning: {text} between the two audits; affected events are uncertain")
    if r.diff.identity_unstable:
        classes = ", ".join(s["unstable_classes"])
        typer.echo(f"  warning: GlobalIds look regenerated for {classes}; all events uncertain")
    moved = [f"{k} {v:+.1f}" for k, v in m["dimensions"].items() if round(v, 1)]
    if moved:
        typer.echo("  MHI by dimension: " + ", ".join(moved))
    if events:
        _print_events(r)


def _print_events(r: ComparisonResult) -> None:
    for cls, kinds in r.summary["changes_by_class"].items():
        typer.echo(f"  {cls:<20} " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())))
    why = {(i["global_id"], i["rule_id"]): ", ".join(i["paths"]) for i in r.summary["impact"]}
    for e in r.events:
        if e.event == "persistent":
            continue
        cause = why.get((e.global_id, e.rule_id))
        if e.event == "withdrawn":
            detail = "element removed"
        else:
            detail = f"<- {cause} changed" if cause else (e.note or "")
        typer.echo(f"  {e.event:<10} {e.rule_id:<14} {e.element_name or e.global_id or '-':<8} {detail}")


def _comparison_json(r: ComparisonResult) -> dict:
    return {
        "comparison_id": r.comparison_id,
        "base_revision_id": r.base_revision_id,
        "head_revision_id": r.head_revision_id,
        "summary": r.summary,
        "changes": [asdict(c) for c in r.diff.changes],
        "events": [asdict(e) for e in r.events],
    }


def _fmt(v: float | None, spec: str = ">7.1f") -> str:
    return f"{'-':>7}" if v is None else format(v, spec)


def _print_mhi(mhi: MhiResult) -> None:
    gate = f"BLOCKED by {len(mhi.blocking)} blocking finding(s)" if mhi.blocked else "not blocked"
    reach = "" if mhi.entity_coverage is None else f"  elements reached {mhi.entity_coverage:.0f}%"
    label = f"  [{mhi.label}]" if mhi.label else ""
    score = _fmt(mhi.score, ".1f").strip()
    if mhi.score_low is not None and mhi.score_high is not None and mhi.score_high - mhi.score_low >= 0.05:
        score += f" [{mhi.score_low:.1f}-{mhi.score_high:.1f}]"
    typer.echo(f"MHI {score}{label}  coverage {_fmt(mhi.coverage, '.0f').strip()}%{reach}  {gate}")
    typer.echo(f"  {'dimension':<24}{'score':>7}{'weight':>8}{'contrib':>9}{'coverage':>10}")
    for name, d in mhi.dimensions.items():
        cov = _fmt(d.coverage, ">9.0f")
        typer.echo(f"  {name:<24}{_fmt(d.score)}{d.effective_weight:>8.2f}{d.contribution:>9.1f}{cov}%")
    for note in mhi.notes:
        typer.echo(f"  note: {note}")
