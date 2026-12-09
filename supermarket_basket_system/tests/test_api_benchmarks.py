from .conftest import client_for, make_config


def test_benchmark_reports_every_operation_and_agreement(client):
    body = client.get("/api/benchmarks", params={"repeats": 2}).json()
    assert (body["baskets"], body["items"], body["pairs"]) == (4, 4, 5)
    assert body["graph_matches_sql"] is True
    assert body["pairs_compared"] == 5
    names = [o["operation"] for o in body["operations"]]
    assert names[0] == "graph build" and "SQL self-join top pairs" in names
    assert all(o["best_seconds"] >= 0 and o["complexity"] for o in body["operations"])


def test_graph_that_misses_a_basket_no_longer_matches_sql(app):
    """The agreement check compares every pair, so one missing basket must show up."""
    app.algorithms.graph.remove_basket({"bread", "butter"})
    sql = {(r.item_a, r.item_b): int(r.baskets) for r in app.repo.sql_top_pairs(100).itertuples()}
    graph = {(a, b): int(w) for a, b, w in app.algorithms.graph.edges()}
    assert graph != sql


def test_benchmark_on_empty_database(tmp_path):
    body = client_for(make_config(tmp_path)).get("/api/benchmarks").json()
    assert body["baskets"] == 0 and body["graph_matches_sql"] is True


def test_benchmark_rejects_bad_repeats(client):
    assert client.get("/api/benchmarks", params={"repeats": 0}).status_code == 422
