"""Standalone HTML report for one beam analysis run (P19/R6). Every value is escaped."""

from __future__ import annotations

import math
from html import escape

from axiom.beam_analysis import BUCKLING_CAVEAT, LABEL

_STYLE = (
    "body{font:14px system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#111}"
    ".warn{border:2px solid #b00;color:#b00;padding:8px 12px;font-weight:600}"
    "td,th{text-align:left;padding:3px 12px 3px 0;vertical-align:top}"
)


def ratio_text(x: float) -> str:
    """Three decimals that never round a ratio across 1 (1.0004 shows 1.001, 0.9996 shows 0.999)."""
    text = f"{x:.3f}"
    if x > 1 and float(text) <= 1:
        return f"{math.ceil(x * 1000) / 1000:.3f}"
    if x < 1 and float(text) >= 1:
        return f"{math.floor(x * 1000) / 1000:.3f}"
    return text


def _rows(pairs: list[tuple[str, object]]) -> str:
    return "".join(f"<tr><th>{escape(k)}</th><td>{escape(str(v))}</td></tr>" for k, v in pairs)


def _inputs(i: dict) -> list[tuple[str, object]]:
    pairs: list[tuple[str, object]] = [
        ("E", "—" if i.get("e_pa") is None else f"{i['e_pa'] / 1e9:g} GPa"),
        ("I", "—" if i.get("i_m4") is None else f"{i['i_m4']:g} m⁴"),
        ("Supports", f"{i.get('support_start') or '—'} / {i.get('support_end') or '—'}"),
        ("Axis endpoints are the support centres", "yes" if i.get("idealization_confirmed") else "no"),
    ]
    for n, load in enumerate(i.get("loads") or ()):
        q, f = load.get("udl_n_per_m"), load.get("factor")
        pairs.append(
            (f"Load {n + 1}", f"{'—' if q is None else f'{q / 1e3:g} kN/m'} × {f if f is not None else '—'}")
        )
    return pairs


def _mpa(value: float | None) -> str:
    return (
        "not computed (section modulus or shear area unknown)" if value is None else f"{value / 1e6:.3f} MPa"
    )


def _checks(r: dict) -> list[tuple[str, object]]:
    if r.get("deflection_ratio") is None:  # runs stored before the limits were added
        return []
    ratio = r["bending_utilisation"]
    return [
        ("Max shear V", f"{r['max_shear_n'] / 1e3:.3f} kN"),
        ("Bending stress σ = M/W", _mpa(r["bending_stress_pa"])),
        ("Shear stress τ", _mpa(r["shear_stress_pa"])),
        (
            "σ / f_y (no partial factors)",
            "not computed (f_y unknown or material not steel)" if ratio is None else ratio_text(ratio),
        ),
        ("Deflection limit", f"{r['deflection_limit_m'] * 1e3:.3f} mm, {r['deflection_limit_label']}"),
        ("Limit source", r["deflection_limit_source"]),
        ("Deflection / limit", ratio_text(r["deflection_ratio"])),
        ("Caution", BUCKLING_CAVEAT),
    ]


def _results(r: dict) -> list[tuple[str, object]]:
    return [
        ("Factored load w", f"{r['w_n_per_m'] / 1e3:.3f} kN/m"),
        ("Reaction, start", f"{r['reaction_start_n'] / 1e3:.3f} kN"),
        ("Reaction, end", f"{r['reaction_end_n'] / 1e3:.3f} kN"),
        ("Max moment (midspan)", f"{r['max_moment_nm'] / 1e3:.3f} kN·m"),
        ("Max deflection (midspan)", f"{r['max_deflection_m'] * 1e3:.3f} mm"),
        *_checks(r),
    ]


def to_html(run: dict) -> str:
    geo = run["geometry_json"]
    span = "unavailable" if geo is None else f"{geo['span_m']:.3f} m (from {geo['source']})"
    meta = [
        ("Revision", run["revision_id"]),
        ("IFC SHA-256", run["ifc_sha256"]),
        ("Beam GlobalId", run["beam_global_id"]),
        ("Method", run["method_version"]),
        ("Span", span),
        ("Outcome", run["outcome"]),
        ("Run by", f"{run['actor']} at {run['created_at']}"),
    ]
    if run["reason"]:
        meta.append(("Reason", run["reason"]))
    if run["missing_json"]:
        meta.append(("Missing inputs", ", ".join(run["missing_json"])))
    body = [f"<p class=warn>{escape(run['warning'])}. {escape(LABEL)}.</p>", f"<table>{_rows(meta)}</table>"]
    body += ["<h2>Inputs</h2>", f"<table>{_rows(_inputs(run['inputs_json']))}</table>"]
    if run["result_json"]:
        r = run["result_json"]
        body += ["<h2>Results</h2>", f"<table>{_rows(_results(r))}</table>"]
        if r.get("assumptions"):
            items = "".join(f"<li>{escape(a)}</li>" for a in r["assumptions"])
            body += ["<h2>Assumptions</h2>", f"<ul>{items}</ul>"]
    title = f"Beam analysis {run['id']}"
    return (
        f"<!doctype html><html><head><meta charset=utf-8><title>{escape(title)}</title>"
        f"<style>{_STYLE}</style></head><body><h1>{escape(title)}</h1>{''.join(body)}</body></html>"
    )
