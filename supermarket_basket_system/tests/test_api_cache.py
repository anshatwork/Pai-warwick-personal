import sqlite3

import pytest

from api.graph_cache import change_counter, graph_cache
from basket_system.app import BasketApplication

from .conftest import client_for, make_config


@pytest.fixture(autouse=True)
def empty_cache():
    graph_cache.clear()
    graph_cache.hits = graph_cache.misses = 0


def also_bread(client):
    return {r["item"] for r in client.get("/api/items/bread/also-bought").json()}


def test_second_request_reuses_the_graph(client):
    also_bread(client)
    assert (graph_cache.hits, graph_cache.misses) == (0, 1)
    also_bread(client)
    also_bread(client)
    assert (graph_cache.hits, graph_cache.misses) == (2, 1)


def test_api_edit_is_visible_to_the_next_request(client):
    assert also_bread(client) == {"butter", "milk", "jam"}
    client.post("/api/baskets/items", json={"member_id": 1, "purchase_date": "2015-01-01", "item": "tea"})
    assert "tea" in also_bread(client)
    assert graph_cache.misses == 2  # rebuilt, not served stale


def test_edit_made_by_another_process_is_noticed(tmp_path, raw_df):
    """The CLI uses its own connection; the API must still rebuild afterwards."""
    csv = tmp_path / "tiny.csv"
    raw_df.to_csv(csv, index=False)
    config = make_config(tmp_path, csv)
    loader = BasketApplication(config)
    loader.import_csv()
    loader.close()
    client = client_for(config)
    assert "tea" not in also_bread(client)

    other = BasketApplication(config)  # simulates the CLI editing the same file
    other.repo.add_basket_item(1, "2015-01-01", "tea")
    other.close()
    assert "tea" in also_bread(client)


def test_change_counter_moves_on_write_and_is_none_without_a_database(tmp_path):
    assert change_counter(tmp_path / "missing.db") is None
    (tmp_path / "junk.db").write_bytes(b"not sqlite" * 10)
    assert change_counter(tmp_path / "junk.db") is None
    path = tmp_path / "t.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE t(x)")
    before = change_counter(path)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO t VALUES (1)")
    assert change_counter(path) == before + 1


def test_cached_empty_graph_is_replaced_after_import(tmp_path, raw_df):
    csv = tmp_path / "tiny.csv"
    raw_df.to_csv(csv, index=False)
    client = client_for(make_config(tmp_path, csv))
    assert client.get("/api/pairs/top").json() == []
    assert client.get("/api/pairs/top").json() == []
    assert graph_cache.hits == 1  # the empty graph really was cached
    assert client.post("/api/import", params={"confirm": True}).status_code == 200
    assert client.get("/api/pairs/top", params={"k": 1}).json()[0]["item_a"] == "bread"
