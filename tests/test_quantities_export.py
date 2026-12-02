"""Quantity downloads carry the JSON numbers, with unit, method and delta."""

import csv
import io

import pytest
from openpyxl import load_workbook

from tests.test_api import V1, _model, _upload, client  # noqa: F401 - client is a fixture

COLUMNS = [
    "group",
    "qto",
    "quantity",
    "method",
    "unit",
    "total",
    "elements",
    "missing",
    "previous",
    "change",
    "min",
    "max",
]


def test_quantities_csv_matches_json_and_carries_the_delta(client, ifc_path):  # noqa: F811
    c = client
    mid = _model(c)
    r1 = _upload(c, mid, ifc_path("rev1"))["result"]["revision_id"]
    r2 = _upload(c, mid, ifc_path("rev2"))["result"]["revision_id"]
    url, params = f"{V1}/revisions/{r2}/quantities", {"by": "class", "against": r1}
    data = c.get(url, params=params).json()

    res = c.get(url, params=params | {"format": "csv"})
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert res.text.startswith("﻿")  # Excel reads UTF-8 only with a BOM
    rows = list(csv.DictReader(io.StringIO(res.text.lstrip("﻿"))))
    assert list(rows[0]) == COLUMNS
    assert all(r["method"] in ("qto", "geometry") for r in rows)

    key = lambda r: (r["group"], r["qto"], r["quantity"], r["method"])  # noqa: E731
    by_key = {key(r): r for r in rows}
    for j in data["rows"]:
        row = by_key[key(j)]
        for field in ("total", "min", "max"):
            assert (float(row[field]) if row[field] else None) == j[field]
        assert row["unit"] == (j["unit"] or "")
    height = by_key[("IfcWall", "Qto_WallBaseQuantities", "Height", "qto")]
    assert (height["total"], height["min"], height["max"]) == ("", "3.0", "3.0")
    assert height["previous"] == height["change"] == ""
    changed = [d for d in data["delta"] if d["old"] is not None and d["new"] is not None]
    assert changed, "fixture rev1 -> rev2 is expected to change a quantity"
    d = changed[0]
    assert float(by_key[key(d)]["change"]) == round(d["new"] - d["old"], 6)
    assert len(rows) == len({key(x) for x in data["rows"] + data["delta"]})  # removed groups stay listed


@pytest.mark.parametrize("suffix", ["", "/export"])
def test_quantities_xlsx_matches_csv(client, ifc_path, suffix: str) -> None:  # noqa: F811
    model = _model(client)
    r1 = _upload(client, model, ifc_path("rev1"))["result"]["revision_id"]
    r2 = _upload(client, model, ifc_path("rev2"))["result"]["revision_id"]
    url = f"{V1}/revisions/{r2}/quantities{suffix}"
    params = {"by": "class", "against": r1}

    xlsx = client.get(url, params=params | {"format": "xlsx"})
    assert xlsx.status_code == 200, xlsx.text
    assert xlsx.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    filename = f"axiom-quantities-r{r2}-by-class.xlsx"
    assert xlsx.headers["content-disposition"] == f'attachment; filename="{filename}"'
    csv_params = params if suffix else params | {"format": "csv"}
    csv_response = client.get(url, params=csv_params)
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")

    workbook = load_workbook(io.BytesIO(xlsx.content))
    assert len(workbook.sheetnames) == 1
    workbook_rows = list(workbook.active.values)
    csv_header, *csv_rows = csv.reader(io.StringIO(csv_response.content.decode("utf-8-sig")))
    assert list(workbook_rows[0]) == csv_header == COLUMNS
    # openpyxl serializes numbers with 16 significant digits.
    expected_rows = [
        tuple(value or None for value in row[:5])
        + tuple(pytest.approx(float(value), rel=1e-15, abs=0) if value else None for value in row[5:])
        for row in csv_rows
    ]
    assert len(workbook_rows) == len(csv_rows) + 1
    assert workbook_rows[1:] == expected_rows
