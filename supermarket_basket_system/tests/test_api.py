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
