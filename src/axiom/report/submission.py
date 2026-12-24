"""Deterministic draft archive for Kazakhstan expertise submissions."""

import hashlib
import io
import json
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from axiom.i18n import Lang
from axiom.report import FORMATS, render
from axiom.report.bcf import to_bcf

FORMAT_NOTES = {  # kk falls back to ru until a reviewed kk string exists
    "en": "Qportal / epsd.kz has not published an official submission format. "
    "This draft is pending Gosexpertiza guidance.",
    "ru": "Qportal / epsd.kz не опубликовал официальный формат подачи. "
    "Этот черновик ожидает разъяснений Госэкспертизы.",
}


def build_submission(
    report: dict,
    model: bytes,
    requirements: dict[str, bytes],
    certificate: dict | None = None,
    *,
    lang: Lang = "ru",
) -> bytes:
    """Package the stored revision, reports, open issues and recorded requirements."""
    created_at = report["reproducibility"].get("created_at") or "1980-01-01T00:00:00Z"
    canonical = {key: value for key, value in report.items() if key != "precheck"}
    entries = {
        "model/revision.ifc": (model, "application/x-step", "ifc_revision"),
        "report/audit.html": (_report_bytes(report, "html", lang), FORMATS["html"], "audit_report"),
        "report/audit.json": (_report_bytes(canonical, "json", lang), FORMATS["json"], "audit_report"),
        "issues/audit.bcf": (to_bcf(report, created_at=created_at), FORMATS["bcf"], "bcf_3_0_issues"),
    }
    for name, data in requirements.items():
        path = PurePosixPath(name)
        if (
            not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or "\x00" in name
            or path.as_posix() != name
        ):
            raise ValueError("invalid requirement archive path")
        media_type = "application/xml" if path.suffix == ".ids" else "application/yaml"
        entries[f"requirements/{path}"] = (data, media_type, "requirement")
    if certificate is not None:
        entries["certificate/certificate.json"] = (_json(certificate), "application/json", "certificate")

    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        manifest_entries = []
        for path, (data, media_type, role) in sorted(entries.items()):
            archive.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)
            manifest_entries.append(
                {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
                 "media_type": media_type, "role": role}
            )  # fmt: skip
        manifest = {
            "format": "axiom-submission/0-draft",
            "official_format": None,
            "format_note": FORMAT_NOTES.get(lang, FORMAT_NOTES["ru"]),
            "entries": manifest_entries,
        }
        archive.writestr(ZipInfo("manifest.json"), _json(manifest), compress_type=ZIP_DEFLATED)
    return output.getvalue()


def _report_bytes(report: dict, fmt: str, lang: Lang) -> bytes:
    rendered = render(report, fmt, lang)
    return rendered.encode("utf-8") if isinstance(rendered, str) else rendered


def _json(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
