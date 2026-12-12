"""BCF 3.0 and 2.1 export of open findings via IfcOpenShell's bcf-client (models from the official XSDs).

2.1 exists for Revit: most Revit BCF add-ins and Autodesk Construction Cloud import 2.1 only. Components carry
the element's IfcElement.Tag as AuthoringToolId (Revit writes its ElementId there) next to the IfcGuid.

One topic per fail/warning finding. Topic GUIDs derive from the finding identity_key, so re-exporting a later
audit updates the same topics in a BCF tool instead of duplicating them. Viewpoints select the element by
GlobalId. BCF 3.0 requires a camera: it looks at the element's placement origin (stored at extraction)
from a fixed offset, or gives an overview of the model origin when the element has no placement.
"""

from __future__ import annotations

import datetime
import io
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
from bcf import v2, v3
from bcf.geometry import camera_vectors_from_target_position
from bcf.v2 import bcfxml as bcfxml2
from bcf.v2 import topic as topic2
from bcf.v2 import visinfo as visinfo2
from bcf.v3 import bcfxml as bcfxml3
from bcf.v3 import model as mdl
from bcf.v3 import topic as topic3
from bcf.v3 import visinfo as visinfo3
from xsdata.models.datatype import XmlDateTime

OPEN = frozenset({"fail", "warning"})
NAMESPACE = uuid.UUID("6f7d2c1e-3b4a-4f0e-9a8b-41c0f1e2d3a4")  # fixed: same finding -> same topic GUID
AUTHOR = "Axiom BIM"
BCF_STATUS = {
    "open": "Open",
    "in_progress": "In Progress",
    "disputed": "Disputed",
    "accepted": "Accepted",
    "closed": "Closed",
}
FIELD_LABEL = {"state": "State", "assignee": "Assignee", "due_date": "Due date", "note": "Note"}
OVERVIEW_OFFSET_M = np.array((30.0, 30.0, 30.0))
CLOSE_UP_OFFSET_M = np.array((6.0, -8.0, 5.0))  # ~11 m away, from the south-east, above


@dataclass(frozen=True)
class _Api:
    version: str
    mdl: ModuleType
    bcfxml: ModuleType
    topic: ModuleType
    visinfo: ModuleType


APIS = {
    "3.0": _Api("3.0", v3.model, bcfxml3, topic3, visinfo3),
    "2.1": _Api("2.1", v2.model, bcfxml2, topic2, visinfo2),
}


def topic_guid(identity_key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, identity_key))


def to_bcf(
    report: dict,
    version: str = "3.0",
    *,
    created_at: datetime.datetime | str | None = None,
    grouped: bool = False,
) -> bytes:
    api = APIS[version]
    revision = report["audit"]["revision"]
    name = revision.get("project_name") or "Axiom BIM"
    if report["audit"].get("concept"):  # recipients of the file must see it is not for construction
        name = f"Concept only — not for construction: {name}"
    bcf = api.bcfxml.BcfXml.create_new(project_name=name)
    audit_id = report["audit"]["id"]
    if created_at is not None:
        project_key = revision.get("file_sha256") or name
        bcf.project.project_id = str(uuid.uuid5(NAMESPACE, f"project:{project_key}"))
    now = XmlDateTime.from_datetime(_aware(created_at) if created_at else datetime.datetime.now(datetime.UTC))
    open_findings = [f for f in report["findings"] if f["status"] in OPEN]
    for f in _by_rule(open_findings, revision) if grouped else open_findings:
        handler = _topic(api, f, now, audit_id)
        bcf.topics[handler.guid] = handler
    for o in report.get("findings_omitted", []):  # one note topic per capped rule
        handler = _topic(api, _omitted_note(o, audit_id), now, audit_id)
        bcf.topics[handler.guid] = handler
    if version == "3.0":  # 2.1 declares extensions as an XSD file; tools accept topics without one
        bcf.extensions = _extensions([h.topic for h in bcf.topics.values()])
    with tempfile.TemporaryDirectory() as tmp:  # bcf-client saves to a path only
        path = Path(tmp) / "audit.bcf"
        bcf.save(path)
        if created_at is None:
            return path.read_bytes()
        output = io.BytesIO()
        with ZipFile(path) as source, ZipFile(output, "w") as target:
            for entry in sorted(source.namelist()):
                target.writestr(ZipInfo(entry), source.read(entry), compress_type=ZIP_DEFLATED)
        return output.getvalue()


def _by_rule(findings: list[dict], revision: dict) -> list[dict]:
    """One topic per rule selecting all its elements; GUID stable per model and rule across revisions."""
    groups: dict[str, list[dict]] = {}
    for f in findings:
        groups.setdefault(f["rule_id"], []).append(f)
    model_key = revision.get("model_id") or revision.get("project_name") or "model"
    out = []
    for rule_id, fs in groups.items():
        first = next((f for f in fs if f["global_id"]), fs[0])
        worst = "fail" if any(f["status"] == "fail" for f in fs) else "warning"
        out.append({
            **first, "status": worst, "issue": None, "history": None, "global_id": None,
            "element_name": f"{len(fs)} findings", "identity_key": f"rule:{model_key}:{rule_id}",
            "elements": list(dict.fromkeys(
                (f["global_id"], f.get("authoring_tool_id")) for f in fs if f["global_id"]
            )),
        })  # fmt: skip
    return out


def _omitted_note(o: dict, audit_id: int) -> dict:
    return {
        "rule_id": o["rule_id"], "rule_version": "-", "status": "warning", "severity": "info",
        "category": "other", "dimension": "other", "expected": None, "actual": None, "ifc_class": None,
        "element_name": "export", "global_id": None, "identity_key": f"omitted:{audit_id}:{o['rule_id']}",
        "message": f"{o['n']} more of rule {o['rule_id']} not listed; see the app",
    }  # fmt: skip


def _extensions(topics: list[mdl.Topic]) -> mdl.Extensions:
    """BCF 3.0 tools may reject values not declared here; list all five statuses so replies can use any."""

    def used(values) -> list[str]:
        return sorted({v for v in values if v})

    return mdl.Extensions(
        topic_types=mdl.ExtensionsTopicTypes(topic_type=used(t.topic_type for t in topics)),
        topic_statuses=mdl.ExtensionsTopicStatuses(topic_status=list(BCF_STATUS.values())),
        priorities=mdl.ExtensionsPriorities(priority=used(t.priority for t in topics)),
        topic_labels=mdl.ExtensionsTopicLabels(
            topic_label=used(lb for t in topics if t.labels for lb in t.labels.label)
        ),
        users=mdl.ExtensionsUsers(user=used(t.assigned_to for t in topics)),
    )


def _topic(api: _Api, f: dict, now: XmlDateTime, audit_id: int):
    guid = topic_guid(f["identity_key"])
    element = f["element_name"] or f["global_id"] or "project"
    issue = f.get("issue") or {}
    due = issue.get("due_date")
    m = api.mdl
    comments = _comments(m, f.get("history") or [], issue.get("note"), guid, now)
    labels = [f["rule_id"], f["dimension"] or f["category"] or "other"]
    common = dict(
        guid=guid,
        title=f"{f['rule_id']} · {element}: {f['message']}"[:250],
        description=_description(f, audit_id),
        topic_type="Information deficiency" if f["status"] == "fail" else "Warning",
        topic_status=BCF_STATUS[issue.get("state") or "open"],
        assigned_to=issue.get("assignee"),
        due_date=XmlDateTime.from_string(f"{due}T00:00:00Z") if due else None,
        priority=f["severity"],
        creation_date=now,
        creation_author=AUTHOR,
    )
    handler = api.topic.TopicHandler(topic_dir=Path(guid))
    if api.version == "3.0":  # 3.0 nests labels and comments in the topic; 2.1 keeps comments in the markup
        thread = m.TopicComments(comment=comments) if comments else None
        topic = m.Topic(**common, labels=m.TopicLabels(label=labels), comments=thread)
        handler.markup = m.Markup(topic=topic)
    else:
        handler.markup = m.Markup(topic=m.Topic(**common, labels=labels), comment=comments)
    elements = f.get("elements") or ([(f["global_id"], f.get("authoring_tool_id"))] if f["global_id"] else [])
    if elements:
        vi = m.VisualizationInfo(
            guid=str(uuid.uuid5(NAMESPACE, f"{guid}:viewpoint")),
            components=_components(m, elements),
            perspective_camera=_camera(api, f.get("origin_m")),
        )
        handler.add_visinfo_handler(api.visinfo.VisualizationInfoHandler(visualization_info=vi))
    return handler


def _components(m: ModuleType, elements: list[tuple[str, str | None]]):
    return m.Components(
        selection=m.ComponentSelection(
            component=[m.Component(ifc_guid=g, authoring_tool_id=t) for g, t in elements]
        ),
        visibility=m.ComponentVisibility(default_visibility=True),
    )


def _comments(m: ModuleType, history: list[dict], note: str | None, topic: str, now: XmlDateTime) -> list:
    """Issue history (D-41) as dated comments by their author, then the current note. GUIDs are stable."""
    out = [
        m.Comment(
            guid=str(uuid.uuid5(NAMESPACE, f"{topic}:event:{i}")),
            date=XmlDateTime.from_datetime(_aware(e["at"])),
            author=e["author"] or AUTHOR,
            comment=_event_text(e),
        )
        for i, e in enumerate(history)
        if e["field"] != "element"  # links to elements travel as viewpoint components, not as comments
    ]
    if note:
        out.append(
            m.Comment(guid=str(uuid.uuid5(NAMESPACE, f"{topic}:note")), date=now, author=AUTHOR, comment=note)
        )
    return out


def _event_text(e: dict) -> str:
    if e["field"] == "comment":  # imported from BCF: keep the original words
        return e["new"]
    return f"{FIELD_LABEL[e['field']]}: {_shown(e['field'], e['old'])} → {_shown(e['field'], e['new'])}"


def _shown(field: str, value: str | None) -> str:
    if not value:
        return "—"
    return BCF_STATUS.get(value, value) if field == "state" else value


def _aware(at: datetime.datetime | str) -> datetime.datetime:
    at = datetime.datetime.fromisoformat(at) if isinstance(at, str) else at
    return at if at.tzinfo else at.replace(tzinfo=datetime.UTC)  # SQLite returns naive UTC


def _camera(api: _Api, origin: list[float] | None):
    target, offset = (np.array(origin), CLOSE_UP_OFFSET_M) if origin else (np.zeros(3), OVERVIEW_OFFSET_M)
    return api.visinfo.build_camera_from_vectors(*camera_vectors_from_target_position(target, offset))


def _description(f: dict, audit_id: int) -> str:
    source = (f.get("source") or {}).get("label", "source not recorded")
    return (
        f"{f['message']}\nSource: {source}\nExpected: {f['expected'] or '-'}\nActual: {f['actual'] or '-'}\n"
        f"Element: {f['ifc_class'] or '-'} {f['global_id'] or '(project level)'}\n"
        f"Rule {f['rule_id']} v{f['rule_version']} · severity {f['severity']} · Axiom audit {audit_id} · "
        f"finding {f['identity_key']}"
    )


def clash_to_bcf(project_name: str, run: dict, results: list[dict]) -> bytes:
    """BCF 3.0, one topic per clash, keyed by mode and element pair."""
    api = APIS["3.0"]
    m = api.mdl
    bcf = api.bcfxml.BcfXml.create_new(project_name=project_name or "Axiom BIM")
    now = XmlDateTime.from_datetime(datetime.datetime.now(datetime.UTC))
    clearance = run.get("mode") == "clearance"
    prefix = "clearance" if clearance else "clash"
    for r in results:
        guid = topic_guid(f"{prefix}:{r['a_global_id']}:{r['b_global_id']}")
        title = f"{r['a_ifc_class']} × {r['b_ifc_class']}"
        if clearance:
            title = f"Clearance: {title}"
            measurement = (
                f"Clearance clash, gap {r['distance_m'] * 1000:.6g} mm "
                f"(clearance {run['clearance_m'] * 1000:.6g} mm)."
            )
        else:
            measurement = (
                f"Hard clash, depth {r['depth_m'] * 1000:.0f} mm "
                f"(tolerance {run['tolerance_m'] * 1000:.0f} mm)."
            )
        topic = m.Topic(
            guid=guid,
            title=title,
            description=(
                f"{measurement}\n"
                f"{r['a_model']}: {r['a_ifc_class']} {r['a_global_id']}\n"
                f"{r['b_model']}: {r['b_ifc_class']} {r['b_global_id']}\n"
                f"Axiom clash run {run['id']} · engine {run['engine']}"
            ),
            topic_type="Clash",
            topic_status=BCF_STATUS["open"],
            labels=m.TopicLabels(label=["clash"]),
            creation_date=now,
            creation_author=AUTHOR,
        )
        handler = api.topic.TopicHandler(topic_dir=Path(guid))
        handler.markup = m.Markup(topic=topic)
        components = [m.Component(ifc_guid=g) for g in (r["a_global_id"], r["b_global_id"])]
        vi = m.VisualizationInfo(
            guid=str(uuid.uuid5(NAMESPACE, f"{guid}:viewpoint")),
            components=m.Components(
                selection=m.ComponentSelection(component=components),
                visibility=m.ComponentVisibility(default_visibility=True),
            ),
            perspective_camera=_camera(api, [r["x"], r["y"], r["z"]]),
        )
        handler.add_visinfo_handler(api.visinfo.VisualizationInfoHandler(visualization_info=vi))
        bcf.topics[guid] = handler
    bcf.extensions = _extensions([h.topic for h in bcf.topics.values()])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "clash.bcf"
        bcf.save(path)
        return path.read_bytes()
