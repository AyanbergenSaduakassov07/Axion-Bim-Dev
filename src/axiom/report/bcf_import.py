"""BCF 2.1 / 3.0 import: parse an uploaded zip into plain topics. The zip is untrusted input.

Limits (named below) bound entries, bytes and path shapes; XML with a DOCTYPE or ENTITY declaration is
refused, which rules out entity expansion and external entities in the stdlib parser.
"""

from __future__ import annotations

import datetime
import io
import re
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree as ET

MAX_UPLOAD_BYTES = 64 * 1024 * 1024
MAX_ENTRIES = 20_000
MAX_UNCOMPRESSED_BYTES = 256 * 1024 * 1024  # declared sizes of all entries, snapshots included
MAX_XML_BYTES = 8 * 1024 * 1024  # one markup or viewpoint file
MAX_XML_TOTAL_BYTES = 64 * 1024 * 1024  # all XML actually read
MAX_TOPICS = 10_000
_DTD = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


class BcfError(ValueError):
    """The file is not an acceptable BCF zip (reported to the caller as 400)."""


@dataclass(frozen=True)
class BcfComment:
    guid: str
    author: str | None
    at: datetime.datetime | None
    text: str


@dataclass(frozen=True)
class BcfTopic:
    guid: str
    title: str
    description: str
    status: str | None
    assignee: str | None
    due_date: datetime.date | None
    comments: tuple[BcfComment, ...]
    ifc_guids: tuple[str, ...]


def parse_bcf(data: bytes) -> tuple[str, list[BcfTopic]]:
    """Return (BCF version, topics). Raises BcfError on anything malformed or over a limit."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise BcfError("BCF file too large")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise BcfError("not a zip file") from e
    with z:
        _check_entries(z.infolist())
        budget = [MAX_XML_TOTAL_BYTES]
        version = _version(z, budget)
        folders = sorted({n.split("/")[0] for n in z.namelist() if n.endswith("/markup.bcf")})
        if len(folders) > MAX_TOPICS:
            raise BcfError("too many topics")
        return version, [_topic(z, f, budget) for f in folders]


def _check_entries(infos: list[zipfile.ZipInfo]) -> None:
    if len(infos) > MAX_ENTRIES:
        raise BcfError("too many entries in the BCF zip")
    if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED_BYTES:
        raise BcfError("BCF zip expands to too much data")
    for i in infos:
        parts = i.filename.split("/")
        if (
            i.filename.startswith("/")
            or "\\" in i.filename
            or ".." in parts
            or re.match(r"^[A-Za-z]:", i.filename)
        ):
            raise BcfError("unsafe path in the BCF zip")


def _read_xml(z: zipfile.ZipFile, name: str, budget: list[int]) -> ET.Element:
    with z.open(name) as fh:
        raw = fh.read(MAX_XML_BYTES + 1)
    budget[0] -= len(raw)
    if len(raw) > MAX_XML_BYTES or budget[0] < 0:
        raise BcfError("BCF XML too large")
    if _DTD.search(raw):
        raise BcfError("DOCTYPE and ENTITY declarations are not allowed")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as e:
        raise BcfError(f"invalid XML in {name}") from e


def _version(z: zipfile.ZipFile, budget: list[int]) -> str:
    if "bcf.version" not in z.namelist():
        raise BcfError("bcf.version missing: not a BCF file")
    root = _read_xml(z, "bcf.version", budget)
    version = root.get("VersionId") or ""
    if version not in ("2.0", "2.1", "3.0"):
        raise BcfError(f"unsupported BCF version {version!r}")
    return version


def _local(el: ET.Element) -> str:
    return el.tag.rsplit("}", 1)[-1]


def _child(el: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in el if _local(c) == name), None)


def _text(el: ET.Element | None) -> str | None:
    text = (el.text or "").strip() if el is not None else ""
    return text or None


def _when(value: str | None) -> datetime.datetime | None:
    try:
        at = datetime.datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=datetime.UTC)


def _topic(z: zipfile.ZipFile, folder: str, budget: list[int]) -> BcfTopic:
    markup = _read_xml(z, f"{folder}/markup.bcf", budget)
    topic = _child(markup, "Topic")
    if topic is None:
        raise BcfError(f"{folder}/markup.bcf has no Topic")
    comments = tuple(
        _comment(c) for c in markup.iter() if _local(c) == "Comment" and _child(c, "Comment") is not None
    )
    due = _when(_text(_child(topic, "DueDate")))
    prefix = f"{folder}/"
    views = sorted(n for n in z.namelist() if n.startswith(prefix) and n.endswith(".bcfv"))
    guids: dict[str, None] = {}
    for name in views:
        for c in _read_xml(z, name, budget).iter():
            if _local(c) == "Component" and c.get("IfcGuid"):
                guids[c.get("IfcGuid")] = None
    return BcfTopic(
        guid=(topic.get("Guid") or folder).lower(),
        title=_text(_child(topic, "Title")) or "",
        description=_text(_child(topic, "Description")) or "",
        status=topic.get("TopicStatus") or _text(_child(topic, "TopicStatus")),
        assignee=_text(_child(topic, "AssignedTo")),
        due_date=due.date() if due else None,
        comments=comments,
        ifc_guids=tuple(guids),
    )


def _comment(el: ET.Element) -> BcfComment:
    return BcfComment(
        guid=(el.get("Guid") or "").lower(),
        author=_text(_child(el, "Author")),
        at=_when(_text(_child(el, "Date"))),
        text=_text(_child(el, "Comment")) or "",
    )
