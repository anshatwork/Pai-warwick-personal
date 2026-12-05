# Tiny dataset baskets: {bread, butter, milk}, {bread, butter}, {bread, butter, jam}, {milk}.


def test_item_search_prefix_first_and_literal_wildcards(client):
    assert client.get("/api/items/search", params={"q": "B"}).json() == ["bread", "butter"]
    assert client.get("/api/items/search", params={"q": "ter"}).json() == ["butter"]
    assert client.get("/api/items/search", params={"q": "%"}).json() == []
    assert client.get("/api/items/search", params={"q": "_"}).json() == []
    assert client.get("/api/items/search", params={"q": ""}).status_code == 422


def test_repeat_rate(client):
    # member 1 bought bread and butter on two dates; nobody bought milk twice
    body = client.get("/api/items/repeat-rate", params={"min_buyers": 1}).json()
    assert [r["item_name"] for r in body] == ["bread", "butter", "milk", "jam"]
    assert body[0] == {"item_name": "bread", "buyers": 2, "repeat_buyers": 1, "repeat_rate": 0.5}
    assert client.get("/api/items/repeat-rate").json() == []  # default needs 5 buyers


def test_hubs(client):
    body = client.get("/api/graph/hubs", params={"k": 2}).json()
    assert {(r["item"], r["weighted_degree"]) for r in body} == {("bread", 5), ("butter", 5)}


def test_clusters_depend_on_edge_weight(client):
    assert client.get("/api/graph/clusters", params={"min_weight": 2}).json() == [
        {"cluster": 1, "size": 2, "items": ["bread", "butter"]}]
    assert client.get("/api/graph/clusters", params={"min_weight": 1}).json()[0]["size"] == 4
    assert client.get("/api/graph/clusters", params={"min_weight": 4}).json() == []
