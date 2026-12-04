import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_config
from api.main import create_app
from basket_system.app import BasketApplication
from basket_system.config import AppConfig

from .conftest import ROOT


def make_config(tmp_path, csv=None) -> AppConfig:
    return AppConfig(raw_csv=csv or tmp_path / "none.csv", database=tmp_path / "api.db",
                     schema=ROOT / "sql" / "schema.sql", export_dir=tmp_path / "exports",
                     chart_dir=tmp_path / "charts", log_file=tmp_path / "log.txt")


def client_for(config: AppConfig) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_config] = lambda: config
    return TestClient(app)


@pytest.fixture
def client(tmp_path, raw_df) -> TestClient:
    """API backed by a file database loaded with the tiny test dataset."""
    csv = tmp_path / "tiny.csv"
    raw_df.to_csv(csv, index=False)
    config = make_config(tmp_path, csv)
    loader = BasketApplication(config)
    loader.import_csv()
    loader.close()
    return client_for(config)


def test_health():
    response = TestClient(create_app()).get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_cors_allows_frontend_origin():
    response = TestClient(create_app(["http://localhost:5173"])).get(
        "/api/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_summary(client):
    body = client.get("/api/summary").json()
    assert body["baskets"] == 4
    assert body["unique_items"] == 4
    assert body["largest_basket"] == 3


def test_items_most_and_least(client):
    most = client.get("/api/items", params={"limit": 2}).json()
    assert most[0] == {"item_name": "bread", "baskets_containing": 3, "units": 3}
    least = client.get("/api/items", params={"limit": 1, "order": "least"}).json()
    assert least[0]["item_name"] == "jam"


def test_items_rejects_bad_query(client):
    assert client.get("/api/items", params={"limit": 0}).status_code == 422
    assert client.get("/api/items", params={"order": "random"}).status_code == 422


def test_empty_database_returns_zero_counts(tmp_path):
    body = client_for(make_config(tmp_path)).get("/api/summary").json()
    assert body["baskets"] == 0


def test_top_members(client):
    body = client.get("/api/members/top", params={"limit": 2}).json()
    assert body == [{"member_id": 1, "baskets": 2, "items_purchased": 6},
                    {"member_id": 2, "baskets": 1, "items_purchased": 2}]


def test_activity_by_month_and_bad_period(client):
    assert client.get("/api/activity").json() == [{"period": "2015-01", "baskets": 3},
                                                  {"period": "2015-02", "baskets": 1}]
    assert client.get("/api/activity", params={"period": "week"}).status_code == 422


def test_basket_sizes(client):
    assert client.get("/api/basket-sizes").json() == [{"basket_size": 1, "baskets": 1},
                                                      {"basket_size": 2, "baskets": 1},
                                                      {"basket_size": 3, "baskets": 2}]


def total(client, **params) -> int:
    return client.get("/api/records", params=params).json()["total"]


def test_records_filters(client):
    assert total(client) == 9
    assert total(client, member_id=1) == 6
    assert total(client, item="BUTTER") == 3
    assert total(client, start="2015-01-02") == 4
    assert total(client, month=2, year=2015) == 1
    assert total(client, min_size=3) == 6
    assert total(client, member_id=1, start="2015-01-02", end="2015-01-31") == 3


def test_records_paging_has_no_gaps_or_overlaps(client):
    pages = [client.get("/api/records", params={"limit": 4, "offset": o}).json() for o in (0, 4, 8)]
    lines = [(r["transaction_id"], r["item_name"]) for page in pages for r in page["items"]]
    assert [len(p["items"]) for p in pages] == [4, 4, 1]
    assert len(set(lines)) == 9
    assert pages[0]["items"][0]["purchase_date"] == "2015-01-01"


def test_records_rejects_bad_filters(client):
    for params in ({"start": "2015-02-01", "end": "2015-01-01"}, {"min_size": 3, "max_size": 2},
                   {"month": 13}, {"start": "21-07-2015"}, {"limit": 501}, {"offset": -1}):
        assert client.get("/api/records", params=params).status_code == 422, params


def test_get_basket_and_missing_basket(client):
    first = client.get("/api/records", params={"member_id": 1, "limit": 1}).json()["items"][0]
    basket = client.get(f"/api/baskets/{first['transaction_id']}").json()
    assert sorted(r["item_name"] for r in basket) == ["bread", "butter", "milk"]
    assert client.get("/api/baskets/9999").status_code == 404


# Tiny dataset baskets: {bread, butter, milk}, {bread, butter}, {bread, butter, jam}, {milk}.
def test_also_bought_ranks_butter_first_for_bread(client):
    body = client.get("/api/items/BREAD/also-bought", params={"k": 2}).json()
    assert body[0] == {"item": "butter", "co_baskets": 3, "confidence": 1.0, "lift": 1.333}
    assert len(body) == 2


def test_unknown_item_is_404(client):
    assert client.get("/api/items/caviar/also-bought").status_code == 404
    assert client.get("/api/pairs/check", params={"a": "bread", "b": "caviar"}).status_code == 404
    assert client.get("/api/recommendations", params={"items": "caviar"}).status_code == 404


def test_recommendations_and_missing_items_param(client):
    body = client.get("/api/recommendations", params={"items": ["milk"]}).json()
    assert {r["item"] for r in body} == {"bread", "butter"}
    assert body[0]["score"] == 0.5
    assert client.get("/api/recommendations").status_code == 422


def test_top_pairs_and_pair_check(client):
    assert client.get("/api/pairs/top", params={"k": 1}).json() == [
        {"item_a": "bread", "item_b": "butter", "baskets": 3, "support": 0.75, "lift": 1.333}]
    check = client.get("/api/pairs/check", params={"a": "bread", "b": "butter"}).json()
    assert check["often_bought_together"] is True
    assert client.get("/api/pairs/check", params={"a": "milk", "b": "jam"}).json()["co_baskets"] == 0


def test_related_items_bfs_order(client):
    body = client.get("/api/items/milk/related", params={"depth": 2, "min_weight": 1}).json()
    assert body == [{"item": "bread", "hops_from_start": 1}, {"item": "butter", "hops_from_start": 1},
                    {"item": "jam", "hops_from_start": 2}]


def test_frequent_itemsets(client):
    body = client.get("/api/itemsets", params={"min_support": 2}).json()
    assert body == [{"size": 2, "itemset": "bread + butter", "baskets": 3, "support": 0.75}]
    assert client.get("/api/itemsets", params={"max_size": 9}).status_code == 422
