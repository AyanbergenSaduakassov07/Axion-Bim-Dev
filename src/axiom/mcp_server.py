"""Axiom Labs MCP server: author an IFC building element by element, then upload and audit it in Axiom.

Run (stdio): uv run --extra mcp axiom-mcp
Register in Claude Code: claude mcp add axiom -- uv run --directory <repo> --extra mcp axiom-mcp
Env: AXIOM_API_URL (default http://127.0.0.1:8000/api/v1), AXIOM_WEB_URL (default http://localhost:5173),
AXIOM_TOKEN (bearer token when the API runs with auth on).
"""

import json
import logging
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from axiom.authoring import FURNITURE, AuthoringError, Building

log = logging.getLogger(__name__)
API = os.environ.get("AXIOM_API_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")
WEB = os.environ.get("AXIOM_WEB_URL", "http://localhost:5173").rstrip("/")
JOB_TIMEOUT_S = 600

INSTRUCTIONS = f"""Axiom Labs authoring and audit tools. Workflow: create_building → add_elements per storey
(storey index 0 = ground) → copy_storey for typical floors → upload_to_axiom → audit_summary.
Units are metres; x/y are plan coordinates, z is relative to the storey. Element specs (dicts):
- wall: from [x,y], to [x,y], thickness 0.2, external, load_bearing, id (needed to host doors/windows)
- door / window: host (wall id), offset (m from wall start), width, height, sill, fire_rating
- slab / roof: points [[x,y],...] or x,y,width,depth; thickness; top face at z (slab 0, roof at ceiling)
- space: points or rect, name (room number), long_name ('Open office'), category
- column: x,y centre, width, depth; beam: from, to, width, depth (hangs below the ceiling)
- furniture: kind one of {sorted(FURNITURE)}, x,y (corner), rotation deg, optional width/depth/height
- stair: x,y start, direction deg, width 1.2, going 0.3 (one flight climbing the storey height)
Geometry is concept-level and not for construction."""

server = MCPServer(name="axiom-labs", instructions=INSTRUCTIONS)
_state: dict[str, Building] = {}


def _building() -> Building:
    if "current" not in _state:
        raise AuthoringError("no building yet; call create_building first")
    return _state["current"]


def _request(method: str, path: str, body: bytes | None = None, content_type: str | None = None) -> Any:
    headers = {"Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = content_type
    if token := os.environ.get("AXIOM_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{API}{path}", data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 - URL comes from operator env
            return json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Axiom API {method} {path} → {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Axiom API not reachable at {API} ({e.reason}); start it with `bun run dev`"
        ) from e


def _post_json(path: str, data: dict[str, Any]) -> Any:
    return _request("POST", path, json.dumps(data).encode(), "application/json")


def _find_or_create(list_path: str, create_path: str, name: str, extra: dict[str, Any] | None = None) -> int:
    for row in _request("GET", list_path):
        if row.get("name") == name:
            return int(row["id"])
    return int(_post_json(create_path, {"name": name, **(extra or {})})["id"])


def _multipart(fields: dict[str, str], filename: str, payload: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n".encode()
        + payload
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


@server.tool()
def create_building(
    name: str,
    storeys: int = 5,
    storey_height_m: float = 3.6,
    storey_heights_m: list[float] | None = None,
    crs: str | None = None,
) -> dict[str, Any]:
    """Start a new IFC4 building (replaces the current one). Give storeys + storey_height_m, or a list
    storey_heights_m for uneven floors (e.g. a taller ground floor). crs: projected CRS such as
    "EPSG:32642" (UTM 42N, Astana) for georeferencing."""
    heights = storey_heights_m or [storey_height_m] * storeys
    _state["current"] = Building(name, heights, crs=crs)
    return _state["current"].summary()


@server.tool()
def add_elements(storey: int, elements: list[dict[str, Any]]) -> dict[str, Any]:
    """Add element specs to one storey (index 0 = ground). Specs are applied in order, so define a wall
    (with an 'id') before the doors and windows it hosts. Returns the created elements."""
    created = _building().add(storey, elements)
    return {"storey": storey, "created": len(created), "elements": created[:50]}


@server.tool()
def copy_storey(source: int, targets: list[int]) -> dict[str, Any]:
    """Replay every element of storey `source` onto each target storey (typical floors)."""
    return {"created": _building().copy_storey(source, targets)}


@server.tool()
def building_summary() -> dict[str, Any]:
    """Storeys with elevations and element counts per IFC class for the current building."""
    return _building().summary()


@server.tool()
def save_ifc(path: str) -> dict[str, Any]:
    """Write the current building to an .ifc file."""
    target = Path(path).expanduser()
    if target.suffix.lower() != ".ifc":
        raise AuthoringError("path must end in .ifc")
    data = _building().to_bytes()
    target.write_bytes(data)
    return {"path": str(target), "bytes": len(data)}


@server.tool()
def upload_to_axiom(
    project: str, model: str, section: str | None = None, stage: str = "design"
) -> dict[str, Any]:
    """Upload the current building as a new revision of project/model (created if missing), wait for
    ingest and audit, and return revision id, score, gate and the web link."""
    b = _building()
    project_id = _find_or_create("/projects", "/projects", project)
    model_id = _find_or_create(
        f"/projects/{project_id}/models",
        f"/projects/{project_id}/models",
        model,
        {"section": section} if section else None,
    )
    body, ctype = _multipart({"stage": stage}, f"{b.name}.ifc", b.to_bytes())
    job_id = _request("POST", f"/models/{model_id}/revisions", body, ctype)["job_id"]
    deadline = time.monotonic() + JOB_TIMEOUT_S
    while (job := _request("GET", f"/jobs/{job_id}"))["status"] not in ("done", "error"):
        if time.monotonic() > deadline:
            raise RuntimeError(f"job {job_id} still {job['status']} after {JOB_TIMEOUT_S}s")
        time.sleep(1.5)
    if job["status"] == "error":
        raise RuntimeError(f"Axiom job {job_id} failed: {job['error_message']}")
    revisions = _request("GET", f"/models/{model_id}/revisions")
    revision = max(revisions, key=lambda r: r["id"])  # list is oldest-first
    return {
        "project_id": project_id,
        "model_id": model_id,
        "revision_id": revision["id"],
        "audit": audit_summary(revision["id"]),
        "open": f"{WEB}/revisions/{revision['id']}/quality",
        "viewer": f"{WEB}/revisions/{revision['id']}/explorer",
    }


@server.tool()
def list_projects() -> list[dict[str, Any]]:
    """Projects in Axiom with their models."""
    return [
        {
            "id": p["id"],
            "name": p["name"],
            "models": [
                {"id": m["id"], "name": m["name"]} for m in _request("GET", f"/projects/{p['id']}/models")
            ],
        }
        for p in _request("GET", "/projects")
    ]


@server.tool()
def audit_summary(revision_id: int) -> dict[str, Any]:
    """Latest audit of a revision: score, gate decision and the top finding groups."""
    audits = _request("GET", f"/revisions/{revision_id}/audits")
    if not audits:
        return {"revision_id": revision_id, "audit": None}
    audit = audits[0]
    gate = _request("GET", f"/audits/{audit['id']}/gate")
    groups = _request("GET", f"/audits/{audit['id']}/findings/groups")
    return {
        "audit_id": audit["id"],
        "score": audit.get("score"),
        "blocked": audit.get("blocked"),
        "gate": gate.get("decision") if isinstance(gate, dict) else gate,
        "top_findings": [
            {k: g.get(k) for k in ("rule_id", "severity", "status", "n", "sample_message")}
            for g in groups[:12]
        ],
    }


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    server.run()


if __name__ == "__main__":
    main()
