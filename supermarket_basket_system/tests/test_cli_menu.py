"""Scripted sessions for the command-line menu: one test per feature the brief
lists for the user-facing layer (section 6), plus invalid-input handling.

Each test feeds the menu a list of typed answers and records what it prints, so
no person has to type. Tiny dataset baskets (see conftest.py):
  member 1, 2015-01-01: bread, butter, milk     member 2, 2015-01-01: bread, butter
  member 1, 2015-01-02: bread, butter, jam      member 3, 2015-02-15: milk
"""

from __future__ import annotations

import pandas as pd
import pytest

from basket_system.app import BasketApplication
from basket_system.ui_cli import UserInterface


class Script:
    """Plays the user: answers prompts from a list and keeps everything printed."""

    def __init__(self, answers: list[str]) -> None:
        self.answers = iter(answers)
        self.prompts: list[str] = []
        self.lines: list[str] = []

    def input(self, prompt: str) -> str:
        self.prompts.append(prompt)
        try:
            return next(self.answers)
        except StopIteration:  # fail instead of looping forever on a re-prompt
            raise AssertionError(f"Script ran out of answers at prompt {prompt!r}") from None

    def out(self, text: object = "") -> None:
        self.lines.append(str(text))

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def run_menu(app: BasketApplication, *answers: str) -> tuple[Script, UserInterface]:
    """Run the menu with the given answers, then choose 0 (exit)."""
    script = Script([*answers, "0"])
    ui = UserInterface(app, input_fn=script.input, output=script.out)
    ui.run()
    return script, ui


def tx_of(app: BasketApplication, member: int, day: str) -> str:
    return str(app.repo.find_transaction_id(member, day))


# ---- navigation and guards ---------------------------------------------------
def test_exit_and_unknown_option(app):
    script, _ = run_menu(app, "42", "")
    assert script.text.count("Unknown option") == 2


def test_empty_database_asks_for_load_first(app):
    empty = BasketApplication(app.config, db_path=":memory:")
    try:
        script, _ = run_menu(empty, "3")
        assert "load the dataset first" in script.text
    finally:
        empty.close()


# ---- 1. load / refresh -------------------------------------------------------
def test_load_prints_cleaning_report(app):
    script, _ = run_menu(app, "1")
    assert "Import complete" in script.text
    assert "rows_in                 12" in script.text
    assert "exact_duplicate_rows    1" in script.text
    assert app.repo.counts()["baskets"] == 4


# ---- 2-4. view, statistics, filter -------------------------------------------
def test_view_cleaned_records(app):
    _, ui = run_menu(app, "2", "3")
    assert len(ui.last_result) == 3
    assert {"member_id", "purchase_date", "item_name", "basket_size"} <= set(ui.last_result.columns)


def test_summary_statistics(app):
    _, ui = run_menu(app, "3")
    overview = dict(zip(ui.last_result["metric"], ui.last_result["value"], strict=True))
    assert overview["baskets"] == 4 and overview["unique_items"] == 4


# Prompt order: member, item, from, to, month, year, min size, max size.
@pytest.mark.parametrize(("answers", "rows"), [
    (["1", "", "", "", "", "", "", ""], 6),                           # member
    (["", "butter", "", "", "", "", "", ""], 3),                      # item
    (["", "", "2015-01-02", "2015-01-31", "", "", "", ""], 3),        # date range
    (["", "", "", "", "2", "", "", ""], 1),                           # month (February)
    (["", "", "", "", "", "2015", "", ""], 9),                        # year
    (["", "", "", "", "1", "2014", "", ""], 0),                       # month + year, no match
    (["", "", "", "", "", "", "3", ""], 6),                           # basket size
    (["1", "bread", "2015-01-01", "2015-01-01", "", "", "", ""], 1),  # combined
])
def test_filter_records(app, answers, rows):
    _, ui = run_menu(app, "4", *answers)
    assert len(ui.last_result) == rows


def test_invalid_input_is_reprompted_not_fatal(app):
    script, ui = run_menu(app, "4", "abc", "1", "", "21-07-2015", "2015-01-01", "", "13", "", "", "0", "", "")
    assert "Please enter a whole number" in script.text
    assert "Invalid date" in script.text
    assert "whole number from 1 to 12" in script.text  # month 13 rejected
    assert "whole number >= 1" in script.text  # min basket size 0 rejected
    assert len(ui.last_result) == 6


# ---- 5. SQL ------------------------------------------------------------------
def test_sql_select(app):
    _, ui = run_menu(app, "5", "SELECT item_name FROM items ORDER BY item_name")
    assert list(ui.last_result["item_name"]) == ["bread", "butter", "jam", "milk"]


def test_sql_write_is_refused(app):
    script, _ = run_menu(app, "5", "DELETE FROM items")
    assert "Error: Only SELECT" in script.text
    assert app.repo.counts()["unique_items"] == 4


# ---- 6. CRUD -----------------------------------------------------------------
def test_add_item_then_algorithms_see_it(app):
    # Query the graph first so it is built, then edit: a stale graph would miss "tea".
    script, ui = run_menu(app, "8", "a", "bread",
                          "6", "a", "1", "2015-01-01", "Tea", "2",
                          "8", "a", "bread")
    assert "Saved in basket" in script.text
    assert "tea" in set(ui.last_result["item"])  # graph was rebuilt after the edit


def test_update_quantity(app):
    tx = tx_of(app, 2, "2015-01-01")
    run_menu(app, "6", "b", tx, "bread", "5")
    basket = app.repo.get_basket(int(tx))
    assert basket.set_index("item_name").loc["bread", "quantity"] == 5


def test_rename_item_and_collision(app):
    script, _ = run_menu(app, "6", "c", "jam", "Strawberry Jam",
                         "6", "c", "milk", "bread")
    assert "strawberry jam" in app.repo.item_names()
    assert "Error: An item called 'bread' already exists" in script.text
    assert "milk" in app.repo.item_names()


def test_move_basket_date_and_collision(app):
    tx = tx_of(app, 1, "2015-01-01")
    script, _ = run_menu(app, "6", "d", tx, "2015-01-02")
    assert "already has a basket on 2015-01-02" in script.text
    run_menu(app, "6", "d", tx, "2015-01-05")
    assert app.repo.find_transaction_id(1, "2015-01-05") == int(tx)


def test_delete_item_and_view_basket(app):
    tx = tx_of(app, 1, "2015-01-02")
    _, ui = run_menu(app, "6", "e", tx, "jam", "6", "g", tx)
    assert sorted(ui.last_result["item_name"]) == ["bread", "butter"]


def test_delete_basket_needs_confirmation(app):
    tx = tx_of(app, 3, "2015-02-15")
    run_menu(app, "6", "f", tx, "no")
    assert app.repo.counts()["baskets"] == 4
    run_menu(app, "6", "f", tx, "DELETE")
    assert app.repo.counts()["baskets"] == 3


def test_missing_basket_is_reported(app):
    script, _ = run_menu(app, "6", "g", "9999")
    assert "Error: No basket with transaction_id=9999" in script.text


# ---- 7. analytics reports ----------------------------------------------------
@pytest.mark.parametrize(("choice", "first_column"), [
    ("a", "item_name"), ("b", "item_name"), ("c", "member_id"), ("d", "period"),
    ("e", "period"), ("f", "basket_size"), ("g", "item_name"),
])
def test_reports(app, choice, first_column):
    _, ui = run_menu(app, "7", choice)
    assert ui.last_result.columns[0] == first_column


def test_most_frequent_item_is_bread(app):
    _, ui = run_menu(app, "7", "a")
    assert ui.last_result.iloc[0]["item_name"] == "bread"


# ---- 8. algorithms -----------------------------------------------------------
def test_also_bought_and_recommend(app):
    _, ui = run_menu(app, "8", "a", "BREAD")
    assert ui.last_result.iloc[0]["item"] == "butter"
    _, ui = run_menu(app, "8", "b", "milk, jam")
    assert {"bread", "butter"} <= set(ui.last_result["item"])


def test_top_pairs_itemsets_hubs_clusters(app):
    _, ui = run_menu(app, "8", "c")
    assert (ui.last_result.iloc[0]["item_a"], ui.last_result.iloc[0]["item_b"]) == ("bread", "butter")
    _, ui = run_menu(app, "8", "d")
    assert list(ui.last_result["itemset"]) == ["bread + butter"]
    _, ui = run_menu(app, "8", "g")
    assert set(ui.last_result["item"][:2]) == {"bread", "butter"}
    _, ui = run_menu(app, "8", "h", "2")
    assert ui.last_result.iloc[0]["items"] == "bread, butter"
    _, ui = run_menu(app, "8", "i")               # strongest associations, ranked by excess
    assert (ui.last_result.iloc[0]["item_a"], ui.last_result.iloc[0]["excess"]) == ("bread", 0.75)


def test_pair_check_and_bfs(app):
    script, _ = run_menu(app, "8", "e", "bread", "butter")
    assert "often_bought_together   True" in script.text
    # milk's links (to bread and butter) are below chance, so the menu's BFS finds nothing from milk ...
    _, ui = run_menu(app, "8", "f", "milk")
    assert ui.last_result.empty
    # ... while bread's above-chance links reach butter (3 shared baskets) and jam (1).
    _, ui = run_menu(app, "8", "f", "bread")
    assert list(ui.last_result["item"]) == ["butter", "jam"]


def test_algorithm_prints_timings(app):
    script, _ = run_menu(app, "8", "c")
    assert "timings:" in script.text and "graph_build_s" in script.text


# ---- 9. charts ---------------------------------------------------------------
def test_charts_are_saved(app):
    script, _ = run_menu(app, "9", "")
    saved = [line.split("saved ", 1)[1] for line in script.lines if "saved " in line]
    assert len(saved) == 5
    assert all(p.endswith(".png") and (app.config.chart_dir / p.rsplit("/", 1)[1]).exists() for p in saved)


# ---- 10. export --------------------------------------------------------------
def test_export_needs_a_result_first(app):
    script, _ = run_menu(app, "10", "a")
    assert "Nothing to export yet" in script.text


def test_export_filtered_records_to_csv(app):
    script, _ = run_menu(app, "4", "1", "", "", "", "", "", "", "", "10", "a")
    path = next(line.split("saved ", 1)[1] for line in script.lines if "saved " in line)
    assert len(pd.read_csv(path)) == 6


def test_export_full_report(app):
    script, _ = run_menu(app, "10", "b", "10", "c")
    xlsx = next(line.split("saved ", 1)[1] for line in script.lines if line.strip().endswith(".xlsx"))
    assert "overview" in pd.read_excel(xlsx, sheet_name=None)
    assert sum(line.strip().endswith(".csv") for line in script.lines) >= 10
