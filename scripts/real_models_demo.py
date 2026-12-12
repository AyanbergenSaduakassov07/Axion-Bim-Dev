"""Seed the running demo API with real public IFC projects and probe every capability.

uv run python scripts/real_models_demo.py MODELS_DIR OUT_JSON [--write-manifest]
Use an API at 127.0.0.1:8000 with auth off. --write-manifest records accepted uploads in demo/real/.
Models and sources: benchmarks/RESULTS-enterprise.md. IFC files are never committed.
Never aborts on a failure: every step is recorded as ok / fail with the response body.
"""

import argparse
import hashlib
import json
import logging
import time
import traceback
import urllib.error
import urllib.request
from os.path import relpath
from pathlib import Path

API = "http://127.0.0.1:8000/api/v1"
IDS = Path("examples/ids/structural-basic.ids")
MANIFEST = Path(__file__).resolve().parents[1] / "demo" / "real" / "manifest.sha256.json"
# Pilot e2e models (docs/assessment/2026-12-01-pilot-e2e.md), kept in the gitignored demo folder.
PILOT = MANIFEST.parent / "pilot-models"
KZ = {"jurisdiction": "KZ", "object_type": "building"}
LOG: list[dict] = []
log = logging.getLogger(__name__)

# Removed 2026-12-12 (owner: weak or duplicate demo projects): Schependomlaan, ERDC Clinic, bS Revit office,
# European buildings, Chesapeake, IFC4.3 infra scene, "Heritage castle" (= Schependomlaan ARC).
PROJECTS = {
    # "_std" selects a standards pack instead of the structural IDS.
    "Hospital R8, Norway (Revit 2022, 73 MB, KZ ITZ pack)": {
        "_std": KZ,
        "Architecture": [str(PILOT / "ISSUE_098_R8_F1_MAB_AR_M3_XX_XXX_MO_7000.ifc")],
    },
    "School building NUS, Norway (Revit, 57 MB, KZ ITZ pack)": {
        "_std": KZ,
        "Architecture": [str(PILOT / "ISSUE_068_ARK_NUS_skolebygg.ifc")],
    },
    "Viadotto Acerno, Italy (IFC4X3 viaduct)": {
        "Viaduct": [str(PILOT / "Viadotto Acerno.ifc")],
    },
    "Industrial steel structure (Tekla, 2 revisions)": {
        "Steel": [str(PILOT / "ISSUE_102_M3D-CON.ifc"), str(PILOT / "ISSUE_102_M3D-CON-CD.ifc")],
    },
    "Archicad integrated office + FM Digital Hub (IFC4)": {
        "Office ARC": [str(PILOT / "S_Office_Integrated Design Archi.ifc")],
        "Digital Hub FM": [str(PILOT / "FM_ARC_DigitalHub.ifc")],
    },
    # OpenIFC repository (Univ. of Auckland), donated by W. Solihin, CC BY 3.0; IFC4 copies from
    # huggingface.co/datasets/sylvainHellin/ifc-bench projects/west_riverside_hospital.
    "West Riverside Hospital (Revit, IFC4, 7 disciplines, 214 MB)": {
        name: [str(PILOT / "riverside" / f"{file}_ifc4.ifc")]
        for name, file in {
            "Architecture": "arc",
            "Structure": "str",
            "Mechanical (ducts + HVAC piping)": "mech",
            "Plumbing": "plumb",
            "Electrical (circuits, lighting)": "elec",
            "Fire alarm": "fire",
            "Sprinklers": "sprinkle",
        }.items()
    },
    # DURAARK (tib.eu/data/duraark/BuildingData/03_IFC_E57/LTU_A-House_2014-09-25_ifc.zip).
    # shortcut: licence not confirmed (DURAARK terms vary per dataset); local testing only, no screenshots.
    "LTU A-House, Luleå (MagiCAD MEP, 9 models, 419 MB)": {
        name: [str(PILOT / "ltu" / f"LTU_A-House_{file}.ifc")]
        for name, file in {
            "Architecture (redesign)": "redesign",
            "Structure (K-modell)": "K-modell",
            "Plumbing": "Plumbing",
            "Sanitation": "Sanitation",
            "Heating": "Heating",
            "Cooling": "Cooling",
            "Air": "Air",
            "Ducting": "Ducting",
            "Voids (provisions for services)": "VOIDS",
        }.items()
    },
    # VolkerWessels Sixty5, Strijp-S Eindhoven, CC BY 4.0; ifc-bench (huggingface) projects/sixty5.
    "Sixty5 residential tower, Eindhoven (105 apartments, 7 disciplines, 840 MB)": {
        name: [str(PILOT / "sixty5" / f"{file}.ifc")]
        for name, file in {
            "Architecture": "arc",
            "Structure": "str",
            "Facade": "facade",
            "Plumbing": "plumbing",
            "Ventilation": "ventilation",
            "Electrical": "electrical",
            "Kitchens": "kitchen",
        }.items()
    },
    # RWTH Aachen E3D DigitalHub (MIT); ifc-bench projects/digital_hub.
    "RWTH DigitalHub, Aachen (university building, IFC4, ARC + HVAC + plumbing)": {
        name: [str(PILOT / "digitalhub" / f"{file}.ifc")]
        for name, file in {
            "Architecture": "arc",
            "Heating": "heating",
            "Ventilation": "ventilation",
            "Plumbing": "plumbing",
        }.items()
    },
    # download.bimcollab.com/support/bc-example-project_2025.zip (KUBUS sample, free download).
    # shortcut: no redistribution licence; local demo only, do not publish screenshots externally.
    "BIMcollab example office (9 disciplines, design + construction)": {
        name: [str(PILOT / "bimcollab" / f"{file}.ifc")]
        for name, file in {
            "Architecture": "01_BIMcollab_Example_ARC",
            "Structure": "02_BIMcollab_Example_STR_optimized",
            "MEP": "03_BIMcollab_Example_MEP_optimized",
            "Elevator shaft": "04_BIMcollab_Example_Elevatorshaft_optimized",
            "Hollow-core slabs": "05_BIMcollab_Example_Hollow_core_slabs_optimized",
            "Limestone walls": "06_BIMcollab_Example_Limestone_walls_optimized",
            "Structural steel": "07_BIMcollab_Example_Structural_Steel_optimized",
            "Ventilation": "08_BIMcollab_Example_Ventilation_optimized",
            "Heating and plumbing": "09_BIMcollab_Example_Heating_Plumbing_optimized",
        }.items()
    },
    # tib.eu/data/duraark/BuildingData/01_IFC/NBU_MedicalClinic_ifc.zip (DURAARK research set, IFC2x3).
    # shortcut: licence unconfirmed; local demo only. Eng-HVAC skipped: Eng-MEP repeats its ducts.
    "NBU Medical Clinic (Revit, IFC2x3, ARC + STR + MEP + ELE, 256 MB)": {
        name: [str(PILOT / "nbu-clinic" / f"NBU_MedicalClinic_{file}.ifc")]
        for name, file in {
            "Architecture": "Arch",
            "Structure": "Eng-CON",
            "MEP (plumbing + HVAC)": "Eng-MEP",
            "Electrical": "Eng-ELE",
        }.items()
    },
    # Autodesk Research, "published for unrestricted use" (210king.org); DURAARK mirror.
    "Autodesk 210 King Street, Toronto (Revit, 148 MB)": {
        "Architecture": [str(PILOT / "210king" / "Autodesk-Research_210-King.ifc")],
    },
}


def call(method, path, body=None, *, files=None, fields=None, raw=False, timeout=900):
    data, headers = None, {}
    if files:
        b = "----axiomdemo7"
        parts = b""
        for k, v in (fields or {}).items():
            parts += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        name, blob = files
        parts += (
            (
                f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode()
            + blob
            + f"\r\n--{b}--\r\n".encode()
        )
        data, headers["content-type"] = parts, f"multipart/form-data; boundary={b}"
    elif body is not None:
        data, headers["content-type"] = json.dumps(body).encode(), "application/json"
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        blob = r.read()
        return blob if raw else json.loads(blob or b"null")


def step(scope, name, fn):
    t0 = time.perf_counter()
    try:
        out = fn()
        LOG.append({"scope": scope, "step": name, "ok": True, "s": round(time.perf_counter() - t0, 2)})
        return out
    except urllib.error.HTTPError as e:
        err = f"HTTP {e.code}: {e.read()[:600].decode(errors='replace')}"
    except Exception as e:  # noqa: BLE001 - probe records every failure
        err = f"{type(e).__name__}: {e}\n{traceback.format_exc()[-800:]}"
    LOG.append(
        {"scope": scope, "step": name, "ok": False, "s": round(time.perf_counter() - t0, 2), "error": err}
    )
    print(f"FAIL {scope} :: {name} :: {err[:300]}", flush=True)
    return None


def wait(job_id, limit_s=1800):
    t0 = time.time()
    while time.time() - t0 < limit_s:
        job = call("GET", f"/jobs/{job_id}")
        if job["status"] in ("done", "error", "failed"):
            if job["status"] != "done":
                raise RuntimeError(f"job {job_id} {job['status']}: {json.dumps(job)[:600]}")
            return job
        time.sleep(1)
    raise TimeoutError(f"job {job_id} > {limit_s}s")


def probe_revision(scope, pid, rev_id, audit_id):
    step(scope, "revision", lambda: call("GET", f"/revisions/{rev_id}"))
    step(scope, "spatial tree", lambda: call("GET", f"/revisions/{rev_id}/tree"))
    els = step(scope, "elements page", lambda: call("GET", f"/revisions/{rev_id}/elements?limit=50"))
    if els and els["items"]:
        gid = els["items"][0]["global_id"]
        step(scope, "element detail", lambda: call("GET", f"/revisions/{rev_id}/elements/{gid}"))
    step(scope, "element search", lambda: call("GET", f"/revisions/{rev_id}/elements?search=wall&limit=20"))
    for by in ("class", "storey", "material"):
        step(
            scope, f"quantities by {by}", lambda by=by: call("GET", f"/revisions/{rev_id}/quantities?by={by}")
        )
    step(scope, "quantities csv", lambda: call("GET", f"/revisions/{rev_id}/quantities?format=csv", raw=True))
    step(scope, "IFC file download", lambda: len(call("GET", f"/revisions/{rev_id}/file", raw=True)))
    if audit_id:
        step(scope, "audit", lambda: call("GET", f"/audits/{audit_id}"))
        for lang in ("en", "ru", "kk"):
            step(
                scope,
                f"findings {lang}",
                lambda lang=lang: call("GET", f"/audits/{audit_id}/findings?lang={lang}"),
            )
        step(scope, "gate", lambda: call("GET", f"/audits/{audit_id}/gate"))
        step(scope, "health index", lambda: call("GET", f"/audits/{audit_id}/health-index"))
        for fmt in ("json", "csv", "html", "bcf", "bcf21"):
            step(
                scope,
                f"report {fmt}",
                lambda fmt=fmt: len(call("POST", f"/audits/{audit_id}/reports?format={fmt}", raw=True)),
            )
        step(
            scope,
            "report html ru",
            lambda: len(call("POST", f"/audits/{audit_id}/reports?format=html&lang=ru", raw=True)),
        )
    for term in ("wall", "beam", "column", "slab"):
        step(
            scope,
            f"query count {term}",
            lambda term=term: call(
                "POST",
                f"/projects/{pid}/query",
                {
                    "pack": "synthetic-structural@1.0.0",
                    "revision_id": rev_id,
                    "term": term,
                    "aggregate": {"fn": "count", "field": "name"},
                },
            ),
        )
    beams = step(
        scope, "list IfcBeam", lambda: call("GET", f"/revisions/{rev_id}/elements?ifc_class=IfcBeam&limit=3")
    )
    for b in (beams or {}).get("items", [])[:2]:

        def run(b=b):
            job = wait(
                call(
                    "POST",
                    f"/revisions/{rev_id}/analysis-runs",
                    {
                        "beam_global_id": b["global_id"],
                        "e_pa": 210e9,
                        "i_m4": 8.356e-5,
                        "support_start": "pin",
                        "support_end": "roller",
                        "idealization_confirmed": True,
                        "loads": [{"udl_n_per_m": 10e3, "factor": 1.35}],
                    },
                )["job_id"]
            )
            run = call("GET", f"/analysis-runs/{job['result']['analysis_run_id']}")
            return {
                "beam": b.get("name"),
                "outcome": run["outcome"],
                "result": run.get("result_json"),
                "reason": run.get("reason") or run.get("detail"),
            }

        res = step(scope, f"beam check {b.get('name')}", run)
        if res:
            LOG[-1]["detail"] = res


def _structural(model_name: str) -> bool:
    """Models whose discipline the structural IDS fits (pilot e2e: IDS:STR-WALL ran on every AR model)."""
    return any(w in model_name.lower() for w in ("structur", "steel", "slab", "precast", " str"))


def _configure(title: str, pid: int, std: dict | None, models: dict) -> None:
    """IDS library entry, gate policy and standards selection for one demo project."""
    step(
        title,
        "add IDS to library",
        lambda pid=pid: call(
            "POST",
            f"/projects/{pid}/ids",
            files=(IDS.name, IDS.read_bytes()),
            fields={"name": "Structural basic"},
        ),
    )
    if not std and not all(_structural(m) for m in models):
        step(  # no customer IDS exists for these disciplines; the gate must not wait for one
            title,
            "gate policy without required IDS",
            lambda pid=pid: call(
                "PUT",
                f"/projects/{pid}/gate-policy",
                {"min_score": 80, "block_severity": "critical", "require_ids": False},
            ),
        )
    if std:
        step(
            title,
            "select standards",
            lambda pid=pid, std=std: call("PUT", f"/projects/{pid}/standards", std),
        )


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_unique(scope: str, path: Path, seen: dict[str, str], *, digest: str | None = None) -> bool:
    """One building, one upload: the same bytes under two names showed the castle as 'Schependomlaan'."""
    if not path.is_file():  # a missing model fails its own step instead of ending the whole seed
        LOG.append({"scope": scope, "step": "missing file", "ok": False, "error": str(path)})
        print(f"FAIL {scope} :: missing {path}", flush=True)
        return False
    digest = digest if digest is not None else _sha256(path)
    if digest in seen and seen[digest] != scope:
        LOG.append(
            {"scope": scope, "step": "duplicate file", "ok": False, "error": f"same bytes as {seen[digest]}"}
        )
        print(f"FAIL {scope} :: duplicate of {seen[digest]}", flush=True)
        return False
    seen[digest] = scope
    return True


def _approved_paths(
    scope: str, paths: list[Path], seen: dict[str, str], manifest: dict[str, str]
) -> list[Path]:
    approved = []
    for path in paths:
        expected = manifest.get(relpath(path, MANIFEST.parent)) if manifest else None
        digest = _sha256(path) if expected is not None and path.is_file() else None
        if digest is not None and digest != expected:
            file_scope = f"{scope} / {path.name}"
            error = f"manifest SHA-256 mismatch (expected {expected}, got {digest})"
            LOG.append({"scope": file_scope, "step": "manifest check", "ok": False, "error": error})
            log.warning("FAIL %s :: %s", file_scope, error)
            continue
        if not _check_unique(scope, path, seen, digest=digest):
            return []
        approved.append(path)
    return approved


def _upload(
    scope: str,
    pid: int,
    mid: int,
    path: Path,
    fields: dict,
    *,
    manifest: dict[str, str],
    recorded: dict[str, str] | None,
) -> None:
    """One revision: upload, wait for ingest + audit + compare, then probe what the UI reads."""

    def upload_and_wait() -> dict:
        blob = path.read_bytes()
        key = relpath(path, MANIFEST.parent)
        expected = manifest.get(key)
        digest = hashlib.sha256(blob).hexdigest() if expected is not None or recorded is not None else None
        if expected is not None and digest != expected:
            raise ValueError(f"manifest SHA-256 mismatch (expected {expected}, got {digest})")
        job_id = call("POST", f"/models/{mid}/revisions", files=(path.name, blob), fields=fields)["job_id"]
        if recorded is not None and digest is not None:
            recorded[key] = digest
        return wait(job_id)

    job = step(
        f"{scope} / {path.name}",
        "upload + ingest + audit + compare",
        upload_and_wait,
    )
    if not job:
        return
    r = job["result"]
    LOG[-1]["detail"] = {"size_mb": round(path.stat().st_size / 1e6, 1), **r}
    probe_revision(f"{scope} / {path.name}", pid, r["revision_id"], r.get("audit_run_id"))
    if cid := r.get("comparison_id"):
        step(scope, "comparison changes", lambda: call("GET", f"/comparisons/{cid}/changes"))
        step(scope, "comparison events", lambda: call("GET", f"/comparisons/{cid}/events"))


def _clash(title: str, pid: int) -> None:
    def run_clash():
        job = wait(call("POST", f"/projects/{pid}/clash-runs", {"tolerance_m": 0.01})["job_id"], 3600)
        return call("GET", f"/clash-runs/{job['result'].get('clash_run_id') or job['result'].get('run_id')}")

    run = step(title, "clash run (hard)", run_clash)
    if not run:
        return
    LOG[-1]["detail"] = {k: run.get(k) for k in ("status", "result_count", "summary", "engine", "pairs")}
    step(title, "clash results", lambda: call("GET", f"/clash-runs/{run['id']}/results?limit=50"))
    step(title, "clash BCF", lambda: len(call("GET", f"/clash-runs/{run['id']}/bcf", raw=True)))


def _project(
    title: str,
    spec: dict,
    existing: dict[str, int],
    seen: dict[str, str],
    ids_hash: str | None,
    *,
    models_dir: Path,
    manifest: dict[str, str],
    recorded: dict[str, str] | None,
) -> None:
    std = spec.get("_std")
    models = {k: v for k, v in spec.items() if k != "_std"}
    pid = existing.get(title)
    have: dict[str, int] = {}
    if pid is None:
        pid = step(title, "create project", lambda: call("POST", "/projects", {"name": title})["id"])
        if pid is None:
            return
        _configure(title, pid, std, models)
    else:  # rerun: add only the models this project is missing
        have = {m["name"]: m["id"] for m in call("GET", f"/projects/{pid}/models")}
    added = 0
    for mname, files in models.items():
        scope = f"{title} / {mname}"
        if mname in have:
            continue
        paths = _approved_paths(scope, [(models_dir / f).resolve() for f in files], seen, manifest)
        if not paths:
            continue
        mid = step(
            scope,
            "create model",
            lambda mname=mname: call("POST", f"/projects/{pid}/models", {"name": mname})["id"],
        )
        if mid is None:
            continue
        added += 1
        fields = {"geometry": "true", "stage": "unknown"}
        if ids_hash and not std and _structural(mname):  # structural IDS; ARC/MEP get none
            fields["ids_hash"] = ids_hash
        for path in paths:
            _upload(scope, pid, mid, path, fields, manifest=manifest, recorded=recorded)
        step(scope, "issues", lambda mid=mid: call("GET", f"/models/{mid}/issues"))
    if not added:
        return
    step(title, "dashboard", lambda: call("GET", f"/projects/{pid}/dashboard"))
    step(title, "coordination", lambda: call("GET", f"/projects/{pid}/coordination"))
    if len(models) > 1:
        _clash(title, pid)
    step(
        title,
        "copilot (egress off)",
        lambda: call(
            "POST",
            "/copilot/query",
            {"project_id": pid, "question": "How many walls fail checks?", "consent": False},
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models_dir", type=Path)
    parser.add_argument("out_json", type=Path)
    parser.add_argument("--write-manifest", action="store_true", help="Record accepted IFC uploads.")
    args = parser.parse_args()
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except FileNotFoundError:
        manifest = {}
    recorded: dict[str, str] | None = {} if args.write_manifest else None
    expected = {} if args.write_manifest else manifest
    existing = {p["name"]: p["id"] for p in call("GET", "/projects")}
    up = step("IDS", "upload IDS", lambda: call("POST", "/ids", files=(IDS.name, IDS.read_bytes())))
    ids_hash = (up or {}).get("ids_hash") or (up or {}).get("sha256") or (up or {}).get("hash")
    seen: dict[str, str] = {}
    for title, spec in PROJECTS.items():
        _project(
            title,
            spec,
            existing,
            seen,
            ids_hash,
            models_dir=args.models_dir.expanduser(),
            manifest=expected,
            recorded=recorded,
        )
        args.out_json.write_text(json.dumps(LOG, indent=1))
    if recorded:
        MANIFEST.write_text(
            json.dumps(manifest | recorded, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    fails = [x for x in LOG if not x["ok"]]
    print(f"DONE steps={len(LOG)} fails={len(fails)}", flush=True)


if __name__ == "__main__":
    main()
