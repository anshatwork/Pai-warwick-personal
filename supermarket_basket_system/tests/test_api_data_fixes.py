"""Manager tools for malformed data. Tiny dataset (conftest.py): CSV line 12
has no member number, line 13 has the date 99-99-2015."""

from api.dependencies import get_config
from basket_system.data_fixes import DataFixService
from tests.conftest import client_for


def open_rows(client):
    return client.get("/api/data-issues").json()


def test_import_keeps_rejected_rows(client):
    body = open_rows(client)
    assert body["counts"] == {"open": 2, "fixed": 0, "discarded": 0}
    assert [(r["line_no"], r["reason"]) for r in body["rows"]] == [
        (12, "missing value"), (13, "date could not be read")]


def test_fix_adds_the_line_once(client):
    row = open_rows(client)["rows"][1]
    fixed = {"member_id": 4, "purchase_date": "2015-09-09", "item": "Eggs"}
    basket = client.post(f"/api/data-issues/{row['row_id']}/fix", json=fixed)
    assert basket.status_code == 200 and basket.json()[0]["item_name"] == "eggs"
    assert client.post(f"/api/data-issues/{row['row_id']}/fix", json=fixed).status_code == 409
    assert client.get("/api/data-issues", params={"status": "fixed"}).json()["rows"][0]["transaction_id"] == \
        basket.json()[0]["transaction_id"]
    assert client.get("/api/audit").json()[0]["action"] == "FIX_REJECTED_ROW"


def test_fix_validates_values_and_discard(client):
    row_id = open_rows(client)["rows"][0]["row_id"]
    bad = {"member_id": 0, "purchase_date": "2015-09-09", "item": "eggs"}
    assert client.post(f"/api/data-issues/{row_id}/fix", json=bad).status_code == 422
    assert client.post(f"/api/data-issues/{row_id}/discard").status_code == 204
    assert client.post(f"/api/data-issues/{row_id}/discard").status_code == 409
    assert client.post("/api/data-issues/999/discard").status_code == 404
    assert open_rows(client)["counts"]["discarded"] == 1


def test_staff_cannot_use_data_fixes(client):
    staff = client_for(client.app.dependency_overrides[get_config](), role="staff")
    assert staff.get("/api/data-issues").status_code == 403
    assert staff.post("/api/items/merge", json={"source": "jam", "target": "butter"}).status_code == 403


def test_merge_adds_quantities_where_a_basket_has_both(client):
    # Member 1 on 2015-01-02 has bread and butter (quantity 1 each).
    result = client.post("/api/items/merge", json={"source": "Butter", "target": "bread"}).json()
    assert result == {"source": "butter", "target": "bread", "lines_moved": 3}
    lines = client.get("/api/records", params={"member_id": 1, "start": "2015-01-02", "end": "2015-01-02"}).json()
    assert {r["item_name"]: r["quantity"] for r in lines["items"]} == {"bread": 2, "jam": 1}
    assert client.get("/api/items/butter/also-bought").status_code == 404   # graph rebuilt, name gone
    assert client.post("/api/items/merge", json={"source": "bread", "target": "bread"}).status_code == 422
    assert client.post("/api/items/merge", json={"source": "caviar", "target": "bread"}).status_code == 404


def test_similar_item_names(app):
    app.repo.add_basket_item(5, "2015-03-01", "yoghurt")
    app.repo.add_basket_item(6, "2015-03-01", "yogurt")
    app.repo.add_basket_item(7, "2015-03-01", "yogurt")
    pairs = DataFixService(app.repo).similar_items(0.85)
    assert pairs[0]["item_a"] == "yoghurt" and pairs[0]["item_b"] == "yogurt"
    assert pairs[0]["suggested_target"] == "yogurt"            # used in more baskets
    assert all(p["similarity"] >= 0.85 for p in pairs)
