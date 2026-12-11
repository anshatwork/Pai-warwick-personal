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


def test_crud_rejects_ambiguous_dates_instead_of_guessing(app):
    # '01-02-2015' is 1 Feb in the CSV's day-first format, but pandas would read it as 2 Jan.
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        app.repo.add_basket_item(1, "01-02-2015", "jam")
    tx = app.repo.find_transaction_id(1, "2015-01-01")
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        app.repo.move_basket_date(tx, "03/04/2015")
    from datetime import date
    tx = app.repo.add_basket_item(1, date(2015, 2, 1), "jam")      # date objects are fine
    assert app.repo.get_basket(tx)["purchase_date"].iloc[0] == "2015-02-01"


def test_member_numbers_must_be_positive(app):
    for bad in (0, -5):
        with pytest.raises(ValueError, match="positive"):
            app.repo.add_basket_item(bad, "2015-01-01", "jam")
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):              # the table enforces it too
        app.db.connection.execute("INSERT INTO members(member_id) VALUES (-1)")


def test_deletes_leave_no_empty_baskets_or_orphan_members(app):
    members = app.repo.counts()["unique_members"]                 # 3
    tx = app.repo.add_basket_item(9, "2015-03-01", "eggs")         # new member 9
    assert app.repo.counts()["unique_members"] == members + 1
    app.repo.delete_basket_item(tx, "eggs")                        # last item -> basket -> member
    assert app.repo.counts()["unique_members"] == members
    assert app.repo.find_transaction_id(9, "2015-03-01") is None
    # Member 1 has two baskets: deleting one keeps the member, deleting both removes it.
    app.repo.delete_basket(app.repo.find_transaction_id(1, "2015-01-01"))
    assert app.repo.counts()["unique_members"] == members
    app.repo.delete_basket(app.repo.find_transaction_id(1, "2015-01-02"))
    assert app.repo.counts()["unique_members"] == members - 1


# ---- filters: same answers as the view, but through indexes ------------------------
def _view_lines(app, **f):
    """The old implementation, kept here as a test oracle: filter the view."""
    conds = [("member_id = ?", f.get("member_id")),
             ("item_name LIKE ?", f"%{f['item']}%" if f.get("item") else None),
             ("purchase_date >= ?", f.get("start")), ("purchase_date <= ?", f.get("end")),
             ("basket_size >= ?", f.get("min_size")), ("basket_size <= ?", f.get("max_size")),
             ("CAST(strftime('%m', purchase_date) AS INTEGER) = ?", f.get("month")),
             ("CAST(strftime('%Y', purchase_date) AS INTEGER) = ?", f.get("year"))]
    used = [(sql, v) for sql, v in conds if v is not None]
    where = (" WHERE " + " AND ".join(sql for sql, _ in used)) if used else ""
    return app.repo._df("SELECT * FROM v_basket_lines" + where +
                        " ORDER BY purchase_date, member_id, transaction_id, item_name", [v for _, v in used])


FILTER_CASES = [{}, {"member_id": 1}, {"item": "butter"}, {"item": "BUT"}, {"start": "2015-01-02"},
                {"end": "2015-01-01"}, {"month": 2}, {"year": 2015}, {"year": 2014}, {"min_size": 3},
                {"max_size": 2}, {"member_id": 1, "month": 1, "min_size": 3}, {"item": "milk", "year": 2015}]


@pytest.mark.parametrize("filters", FILTER_CASES)
def test_filters_match_the_view(app, filters):
    app.repo.add_basket_item(7, "2014-12-31", "bread")       # a second year, for the year/month filters
    got = app.repo.filter_lines(limit=None, **filters)
    oracle = filters | ({"item": filters["item"].lower()} if "item" in filters else {})
    assert got.to_dict("records") == _view_lines(app, **oracle).to_dict("records")
    assert app.repo.count_lines(**filters) == len(got)


@pytest.mark.parametrize("filters, index", [
    ({"member_id": 1}, "sqlite_autoindex_transactions_1"), ({"start": "2015-01-02"}, "idx_transactions_date"),
    ({"year": 2015}, "idx_transactions_date"), ({"month": 2}, "idx_transactions_month"),
    ({"item": "butter"}, "idx_basket_items_item")])
def test_each_filter_uses_its_index(app, filters, index):
    plan = app.repo.filter_plan(**filters)
    assert any(index in step for step in plan["detail"]), plan


def test_explain_only_accepts_one_select(app):
    assert "SCAN" in " ".join(app.repo.explain("SELECT * FROM items")["detail"])
    for bad in ("DELETE FROM items", "SELECT 1; DROP TABLE items", "SELECT * FROM nowhere"):
        with pytest.raises(ValueError):
            app.repo.explain(bad)


def test_member_profile_is_derived_not_stored(app):
    p = app.repo.member_profile(1).iloc[0]
    assert (p.baskets, p.first_visit, p.last_visit, p.basket_lines, p.units, p.distinct_items) == \
           (2, "2015-01-01", "2015-01-02", 6, 6, 4)
    assert p.top_items == "bread, butter, jam"                    # 2, 2, then 1 basket; ties by name
    app.repo.add_basket_item(1, "2015-03-03", "tea")               # an edit is reflected at once
    assert app.repo.member_profile(1).iloc[0].last_visit == "2015-03-03"
    with pytest.raises(RecordNotFoundError):
        app.repo.member_profile(404)
