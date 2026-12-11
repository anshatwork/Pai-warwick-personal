import io

import pandas as pd

from .conftest import client_for, make_config


def test_csv_export_matches_json_endpoint(client):
    response = client.get("/api/export/csv", params={"dataset": "items", "limit": 2})
    assert response.headers["content-type"].startswith("text/csv")
    assert 'filename="items.csv"' in response.headers["content-disposition"]
    table = pd.read_csv(io.StringIO(response.text))
    assert table.to_dict(orient="records") == client.get("/api/items", params={"limit": 2}).json()


def test_csv_export_every_dataset_and_bad_name(client):
    for name in ("items", "least_items", "members", "activity", "basket_sizes",
                 "top_pairs", "itemsets", "hubs", "repeat_rate"):
        assert client.get("/api/export/csv", params={"dataset": name}).status_code == 200, name
    assert client.get("/api/export/csv", params={"dataset": "passwords"}).status_code == 422
    assert client.get("/api/export/csv").status_code == 422


def test_excel_report_has_one_sheet_per_table(client):
    response = client.get("/api/export/report.xlsx")
    assert response.status_code == 200
    sheets = pd.read_excel(io.BytesIO(response.content), sheet_name=None)
    assert {"overview", "top_items", "top_pairs_graph", "top_pairs_sql", "frequent_itemsets",
            "strongest_pairs", "association_summary"} <= set(sheets)
    assert sheets["overview"].set_index("metric").loc["baskets", "value"] == 4


def test_excel_report_on_empty_database_is_409(tmp_path):
    assert client_for(make_config(tmp_path)).get("/api/export/report.xlsx").status_code == 409
