"""Item names may contain "/" (9 of 167 real items, e.g. "rolls/buns").
A client sends it as %2F, but the server decodes the path before routing, so
a plain {item} segment stopped at the slash and every such item got a 404.

Tiny dataset baskets: {bread, butter, milk}, {bread, butter}, {bread, butter, jam}, {milk}.
"""

from urllib.parse import quote


def slash_item(client) -> str:
    """Rename jam to a name with a slash; it shares one basket with bread and butter."""
    assert client.patch("/api/items/jam", json={"new_name": "rolls/buns"}).status_code == 200
    return quote("rolls/buns", safe="")      # rolls%2Fbuns, as a browser sends it


def test_algorithm_routes_accept_item_names_with_a_slash(client):
    item = slash_item(client)
    body = client.get(f"/api/items/{item}/also-bought").json()
    assert {r["item"] for r in body} == {"bread", "butter"}
    assert client.get(f"/api/items/{item}/related", params={"depth": 1}).status_code == 200


def test_edit_routes_accept_item_names_with_a_slash(client):
    item = slash_item(client)
    tx = client.get("/api/records", params={"item": "rolls/buns"}).json()["items"][0]["transaction_id"]
    lines = client.patch(f"/api/baskets/{tx}/items/{item}", json={"quantity": 4}).json()
    assert {r["item_name"]: r["quantity"] for r in lines}["rolls/buns"] == 4
    assert client.delete(f"/api/baskets/{tx}/items/{item}").status_code == 204


def test_rename_route_accepts_item_names_with_a_slash(client):
    item = slash_item(client)
    assert client.patch(f"/api/items/{item}", json={"new_name": "buns"}).status_code == 200
    assert client.get("/api/items/buns/also-bought").status_code == 200


def test_unknown_item_with_a_slash_is_still_404(client):
    assert client.get("/api/items/no%2Fsuch/also-bought").status_code == 404
