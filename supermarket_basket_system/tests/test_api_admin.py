import pandas as pd

from .test_api import client, client_for, make_config  # noqa: F401


def test_import_needs_confirm(client):
    assert client.post("/api/import").status_code == 400
    assert client.get("/api/summary").json()["baskets"] == 4  # untouched


def test_import_reports_cleaning_and_undoes_edits(client):
    client.post("/api/baskets/items", json={"member_id": 9, "purchase_date": "2015-03-01", "item": "tea"})
    assert client.get("/api/summary").json()["baskets"] == 5
    body = client.post("/api/import", params={"confirm": True}).json()
    # 12 raw rows: 1 missing member, 1 bad date, 1 exact duplicate -> 9 lines in 4 baskets
    assert body["rows_in"] == 12
    assert body["invalid_date_dropped"] == 1
    assert body["exact_duplicate_rows"] == 1
    assert body["baskets"] == 4
    assert client.get("/api/summary").json()["baskets"] == 4


def test_import_missing_file_and_bad_columns(tmp_path):
    assert client_for(make_config(tmp_path)).post("/api/import", params={"confirm": True}).status_code == 404
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"x": [1]}).to_csv(bad, index=False)
    assert client_for(make_config(tmp_path, bad)).post("/api/import", params={"confirm": True}).status_code == 422
