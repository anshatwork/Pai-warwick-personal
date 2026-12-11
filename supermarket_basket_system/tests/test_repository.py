import pytest

from basket_system.repository import RecordConflictError, RecordNotFoundError


def test_import_counts(app):
    c = app.repo.counts()
    assert c == {"total_records": 10, "basket_lines": 9, "unique_members": 3,
                 "unique_items": 4, "baskets": 4}


def test_filters(app):
    assert len(app.repo.filter_lines(member_id=1)) == 6
    assert len(app.repo.filter_lines(item="BUTTER")) == 3
    assert len(app.repo.filter_lines(start="2015-02-01")) == 1
    assert set(app.repo.filter_lines(min_size=3)["basket_size"]) == {3}
    assert len(app.repo.filter_lines(month=1, year=2015)) == 8


def test_crud_cycle(app):
    tx = app.repo.add_basket_item(9, "2015-03-01", "Eggs", 2)
    assert app.repo.get_basket(tx)["quantity"].item() == 2
    app.repo.update_quantity(tx, "eggs", 5)
    assert app.repo.get_basket(tx)["quantity"].item() == 5
    app.repo.delete_basket_item(tx, "eggs")          # last item -> basket removed
    with pytest.raises(RecordNotFoundError):
        app.repo.get_basket(tx)


def test_delete_basket_cascades(app):
    tx = app.repo.find_transaction_id(1, "2015-01-01")
    app.repo.delete_basket(tx)
    n = app.db.connection.execute("SELECT COUNT(*) FROM basket_items WHERE transaction_id=?", (tx,)).fetchone()[0]
    assert n == 0


def test_select_guard_blocks_writes(app):
    with pytest.raises(ValueError):
        app.repo.run_select("DELETE FROM items")
    with pytest.raises(ValueError):
        app.repo.run_select("SELECT 1; DROP TABLE items")
    with pytest.raises(ValueError, match="readonly"):  # query_only blocks CTE tricks too
        app.repo.run_select("WITH x AS (SELECT 1) INSERT INTO items(item_name) SELECT 'hack' FROM x")
    assert app.repo.run_select("SELECT COUNT(*) AS n FROM items")["n"].item() == 4


def test_graph_matches_sql(app):
    graph_pairs = app.algorithms.top_pairs(1)
    sql_pairs = app.repo.sql_top_pairs(1)
    assert (graph_pairs.loc[0, "item_a"], graph_pairs.loc[0, "baskets"]) == \
           (sql_pairs.loc[0, "item_a"], sql_pairs.loc[0, "baskets"])


def test_charts_and_exports(app):
    paths = app.generate_all_charts()
    assert all(p.exists() and p.stat().st_size > 0 for p in paths)
    assert app.exporter.to_excel(app.full_report(), "report").exists()


def test_edits_that_would_duplicate_a_row_raise_conflict(app):
    # Renaming onto an existing name, or moving member 1's 01-01 basket onto
    # their 02-01 basket, used to leak sqlite3.IntegrityError.
    with pytest.raises(RecordConflictError):
        app.repo.rename_item("milk", "Bread")
    tx = app.repo.find_transaction_id(1, "2015-01-01")
    with pytest.raises(RecordConflictError):
        app.repo.move_basket_date(tx, "2015-01-02")
    with pytest.raises(ValueError):
        app.repo.rename_item("milk", "   ")
    assert app.repo.counts()["unique_items"] == 4  # nothing changed


def test_sql_pairs_are_named_alphabetically_like_the_graph(app):
    # 'zucchini' gets a smaller item_id than 'apple', so ID order is not alphabetical.
    app.repo.add_basket_item(7, "2015-03-01", "zucchini")
    app.repo.add_basket_item(7, "2015-03-01", "apple")
    rows = app.repo.sql_top_pairs(100)
    assert ("apple", "zucchini") in set(zip(rows["item_a"], rows["item_b"], strict=True))
    assert (rows["item_a"] < rows["item_b"]).all()
    app.algorithms.invalidate()
    graph = {(a, b): w for a, b, w in app.algorithms.graph.edges()}
    assert graph == {(r.item_a, r.item_b): r.baskets for r in rows.itertuples()}


# ---- CRUD keeps the co-occurrence graph in step without a rebuild ----------------
def _snapshot(graph):
    return graph.n_baskets, {i: (graph.item_baskets(i), graph.neighbours(i)) for i in graph.items()}


def _rebuilt(app):
    from basket_system.structures import ItemCooccurrenceGraph
    return ItemCooccurrenceGraph.from_baskets(app.repo.all_baskets().values())


def test_edits_update_the_graph_in_place_and_match_a_rebuild(app):
    graph = app.algorithms.graph                       # build it once
    tx = app.add_item(1, "2015-01-01", "tea")          # existing basket gains an item
    app.add_item(1, "2015-01-01", "tea")               # same item again: quantity only
    new_tx = app.add_item(8, "2015-05-05", "Jam")      # brand-new basket
    app.add_item(8, "2015-05-05", "milk")
    app.update_quantity(tx, "bread", 4)
    app.move_basket_date(new_tx, "2015-06-06")
    app.delete_item(tx, "milk")
    app.rename_item("jam", "jam jar")
    app.delete_basket(app.repo.find_transaction_id(2, "2015-01-01"))
    app.delete_item(new_tx, "milk")
    app.delete_item(new_tx, "jam jar")                 # last item: the basket goes too
    assert app.algorithms.graph is graph               # updated, not replaced
    assert _snapshot(graph) == _snapshot(_rebuilt(app))


def test_edits_before_the_graph_is_built_do_not_build_it(app):
    app.algorithms.invalidate()
    app.add_item(5, "2015-03-03", "tea")
    assert app.algorithms.built_graph is None
    assert "tea" in app.algorithms.graph                # built later from the database


def test_graph_rename_moves_edges_and_counts():
    from basket_system.structures import ItemCooccurrenceGraph
    g = ItemCooccurrenceGraph.from_baskets([{"a", "b"}, {"a", "c"}])
    g.rename_item("a", "z")
    assert "a" not in g and g.weight("z", "b") == 1 and g.weight("c", "z") == 1 and g.item_baskets("z") == 2
    with pytest.raises(ValueError):
        g.rename_item("b", "c")


def test_recommend_uses_exact_index_for_several_items_and_falls_back(app):
    exact = app.algorithms.recommend(["Bread", "butter"])
    assert list(exact["item"]) == ["jam", "milk"] and set(exact["method"]) == {"exact"}
    fallback = app.algorithms.recommend(["milk", "jam"])         # no basket holds both
    assert set(fallback["method"]) == {"pairwise"} and {"bread", "butter"} <= set(fallback["item"])
    app.add_item(2, "2015-01-01", "jam")                            # edit drops the index ...
    assert app.algorithms.recommend(["bread", "butter"]).iloc[0]["co_baskets"] == 2   # ... and it is rebuilt
