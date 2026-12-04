from .test_api import client  # noqa: F401  (fixture: API over the tiny dataset)


def basket_of(client, member_id, day):
    rows = client.get("/api/records", params={"member_id": member_id, "start": day, "end": day}).json()
    return rows["items"][0]["transaction_id"]


def test_add_item_creates_basket_then_increments(client):
    new = {"member_id": 9, "purchase_date": "2015-03-01", "item": " Tea ", "quantity": 2}
    first = client.post("/api/baskets/items", json=new)
    assert first.status_code == 201
    assert first.json()[0]["item_name"] == "tea"
    again = client.post("/api/baskets/items", json=new).json()
    assert again[0]["quantity"] == 4


def test_add_item_validates_body(client):
    for bad in ({"member_id": 0, "purchase_date": "2015-03-01", "item": "tea"},
                {"member_id": 9, "purchase_date": "01-03-2015", "item": "tea"},
                {"member_id": 9, "purchase_date": "2015-03-01", "item": "tea", "quantity": 0}):
        assert client.post("/api/baskets/items", json=bad).status_code == 422, bad


def test_update_quantity_and_missing_line(client):
    tx = basket_of(client, 2, "2015-01-01")
    body = client.patch(f"/api/baskets/{tx}/items/bread", json={"quantity": 5}).json()
    assert {r["item_name"]: r["quantity"] for r in body}["bread"] == 5
    assert client.patch(f"/api/baskets/{tx}/items/jam", json={"quantity": 2}).status_code == 404


def test_deleting_last_item_removes_basket(client):
    tx = basket_of(client, 3, "2015-02-15")  # only milk
    assert client.delete(f"/api/baskets/{tx}/items/milk").status_code == 204
    assert client.get(f"/api/baskets/{tx}").status_code == 404


def test_delete_basket(client):
    tx = basket_of(client, 2, "2015-01-01")
    assert client.delete(f"/api/baskets/{tx}").status_code == 204
    assert client.delete(f"/api/baskets/{tx}").status_code == 404
    assert client.get("/api/summary").json()["baskets"] == 3


def test_move_basket_date_and_collision(client):
    tx = basket_of(client, 1, "2015-01-01")
    moved = client.patch(f"/api/baskets/{tx}", json={"purchase_date": "2015-01-05"})
    assert moved.json()[0]["purchase_date"] == "2015-01-05"
    clash = client.patch(f"/api/baskets/{tx}", json={"purchase_date": "2015-01-02"})
    assert clash.status_code == 409


def test_rename_item_and_collision(client):
    assert client.patch("/api/items/jam", json={"new_name": "Strawberry Jam"}).json() == {
        "item_name": "strawberry jam"}
    assert client.get("/api/items/strawberry jam/also-bought").status_code == 200
    assert client.patch("/api/items/milk", json={"new_name": "bread"}).status_code == 409
    assert client.patch("/api/items/caviar", json={"new_name": "roe"}).status_code == 404
    assert client.patch("/api/items/milk", json={"new_name": "  "}).status_code == 422
