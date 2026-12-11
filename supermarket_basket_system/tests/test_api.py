from fastapi.testclient import TestClient

from api.main import create_app

from .conftest import client_for, make_config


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
    assert body[0] == {"item": "butter", "co_baskets": 3, "confidence": 1.0, "lift": 1.333, "excess": 0.75}
    assert len(body) == 2


def test_also_bought_default_ranks_by_excess_and_accepts_other_rankings(client):
    # bread's partners: butter (+0.75 above chance), jam (+0.25), milk (-0.5).
    by_excess = client.get("/api/items/bread/also-bought").json()
    assert [r["item"] for r in by_excess] == ["butter", "jam", "milk"]
    assert by_excess[-1]["excess"] == -0.5
    shared = client.get("/api/items/bread/also-bought", params={"min_baskets": 2}).json()
    assert [r["item"] for r in shared] == ["butter"]
    assert client.get("/api/items/bread/also-bought", params={"by": "popularity"}).status_code == 422


def test_unknown_item_is_404(client):
    assert client.get("/api/items/caviar/also-bought").status_code == 404
    assert client.get("/api/pairs/check", params={"a": "bread", "b": "caviar"}).status_code == 404
    assert client.get("/api/recommendations", params={"items": "caviar"}).status_code == 404


def test_recommendations_and_missing_items_param(client):
    body = client.get("/api/recommendations", params={"items": ["milk"]}).json()
    assert {r["item"] for r in body} == {"bread", "butter"}
    # Default ranking is excess: milk shares 1 basket with each, 1.5 were expected by chance.
    assert body[0]["score"] == -0.5 and body[0]["excess"] == -0.5
    by_confidence = client.get("/api/recommendations", params={"items": ["milk"], "by": "confidence"}).json()
    assert by_confidence[0]["score"] == 0.5
    assert client.get("/api/recommendations").status_code == 422
    # Two items: exact answer from the 3 baskets holding both bread and butter (milk in 1, jam in 1).
    both = client.get("/api/recommendations", params={"items": ["bread", "butter"], "by": "count"}).json()
    assert {r["item"] for r in both} == {"milk", "jam"} and all(r["method"] == "exact" for r in both)
    assert {r["item"]: r["excess"] for r in both} == {"jam": 0.25, "milk": -0.5}   # 1 - 3*(1/4), 1 - 3*(2/4)


def test_top_pairs_and_pair_check(client):
    assert client.get("/api/pairs/top", params={"k": 1}).json() == [
        {"item_a": "bread", "item_b": "butter", "baskets": 3, "support": 0.75, "lift": 1.333, "excess": 0.75}]
    lift_ranked = client.get("/api/pairs/top", params={"k": 5, "by": "lift"}).json()
    assert [p["lift"] for p in lift_ranked] == sorted((p["lift"] for p in lift_ranked), reverse=True)
    assert client.get("/api/pairs/top", params={"by": "confidence"}).status_code == 422
    check = client.get("/api/pairs/check", params={"a": "bread", "b": "butter"}).json()
    assert check["often_bought_together"] is True
    assert (check["expected_co_baskets"], check["excess"]) == (2.25, 0.75)
    assert client.get("/api/pairs/check", params={"a": "milk", "b": "jam"}).json()["co_baskets"] == 0


def test_related_items_bfs_order(client):
    params = {"depth": 2, "min_weight": 1, "above_chance": False}
    body = client.get("/api/items/milk/related", params=params).json()
    assert body == [{"item": "bread", "hops_from_start": 1}, {"item": "butter", "hops_from_start": 1},
                    {"item": "jam", "hops_from_start": 2}]


def test_related_items_follow_only_above_chance_links_by_default(client):
    # milk + bread and milk + butter have lift 2/3, so nothing is reachable from milk.
    assert client.get("/api/items/milk/related", params={"min_weight": 1}).json() == []
    body = client.get("/api/items/bread/related", params={"min_weight": 1}).json()
    assert [r["item"] for r in body] == ["butter", "jam"]
    assert client.get("/api/items/bread/related").json() == []      # default min_weight 10 > 3 baskets


def test_frequent_itemsets(client):
    body = client.get("/api/itemsets", params={"min_support": 2}).json()
    assert body == [{"size": 2, "itemset": "bread + butter", "baskets": 3, "support": 0.75}]
    assert client.get("/api/itemsets", params={"max_size": 9}).status_code == 422
