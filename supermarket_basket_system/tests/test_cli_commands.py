"""One-shot CLI commands, run through ``main(argv)`` exactly as the shell would,
against a config.ini written into a temporary folder.

Tiny dataset (see conftest.py), after cleaning:
  member 1, 2015-01-01: bread, butter, milk     member 2, 2015-01-01: bread, butter
  member 1, 2015-01-02: bread, butter, jam      member 3, 2015-02-15: milk (quantity 2)
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from basket_system import cli
from basket_system.app import BasketApplication
from basket_system.config import AppConfig

ROOT = Path(__file__).resolve().parents[1]


class Runner:
    def __init__(self, ini: Path) -> None:
        self.ini = ini

    def __call__(self, *argv: str) -> tuple[int, str, str]:
        out: list[str] = []
        err: list[str] = []
        code = cli.main(["--config", str(self.ini), *argv], out=out.append, err=err.append)
        return code, "\n".join(out), "\n".join(err)

    def app(self) -> BasketApplication:
        return BasketApplication(AppConfig.from_file(self.ini))


@pytest.fixture
def empty_cli(tmp_path, raw_df) -> Runner:
    raw_df.to_csv(tmp_path / "tiny.csv", index=False)
    ini = tmp_path / "test.ini"
    ini.write_text(f"""[paths]
raw_csv = {tmp_path / 'tiny.csv'}
database = {tmp_path / 'cli.db'}
schema = {ROOT / 'sql' / 'schema.sql'}
export_dir = {tmp_path / 'exports'}
chart_dir = {tmp_path / 'charts'}
log_file = {tmp_path / 'log.txt'}
[algorithms]
min_pair_support = 1
min_itemset_support = 2
""")
    return Runner(ini)


@pytest.fixture
def run(empty_cli) -> Runner:
    assert empty_cli("import")[0] == 0
    return empty_cli


def tx(run: Runner, member: int, day: str) -> str:
    app = run.app()
    try:
        return str(app.repo.find_transaction_id(member, day))
    finally:
        app.close()


def saved_path(out: str) -> Path:
    return Path(next(line for line in out.splitlines() if line.startswith("saved ")).split(" ", 1)[1])


# ---- load, guards, usage errors ------------------------------------------------
def test_commands_need_data_first(empty_cli):
    code, _, err = empty_cli("summary")
    assert code == 1 and "run 'python main.py import' first" in err


def test_import_prints_cleaning_report(empty_cli):
    code, out, _ = empty_cli("import")
    assert code == 0
    assert "rows_in                 12" in out and "exact_duplicate_rows    1" in out


@pytest.mark.parametrize("argv", [
    ["records", "--month", "13"], ["records", "--from", "21-07-2015"],
    ["pairs", "-k", "0"], ["report", "nonsense"], ["no-such-command"],
])
def test_bad_arguments_are_usage_errors(run, argv, capsys):
    with pytest.raises(SystemExit) as exc:
        run(*argv)
    assert exc.value.code == 2
    assert "error:" in capsys.readouterr().err


def test_no_command_opens_the_menu(empty_cli, monkeypatch):
    opened = []

    class FakeMenu:
        def __init__(self, app):
            opened.append(app)

        def run(self):
            opened.append("ran")

    monkeypatch.setattr(cli, "UserInterface", FakeMenu)
    assert empty_cli()[0] == 0
    assert opened[-1] == "ran"


def test_demo_flag_runs_every_feature(empty_cli):
    code, out, _ = empty_cli("--demo")
    assert code == 0
    assert "Top pairs" in out and out.count("chart: ") == 5 and "excel: " in out


# ---- view, statistics, filter, SQL ------------------------------------------------
def test_summary(run):
    code, out, _ = run("summary")
    assert code == 0 and "baskets" in out


@pytest.mark.parametrize(("argv", "rows"), [
    ([], 9),
    (["--member", "1"], 6),
    (["--item", "butter"], 3),
    (["--from", "2015-01-02", "--to", "2015-01-31"], 3),
    (["--month", "2"], 1),
    (["--year", "2015", "--month", "1"], 8),
    (["--min-size", "3"], 6),
    (["--limit", "2"], 2),
])
def test_records_filters(run, argv, rows):
    code, out, _ = run("records", "--limit", "0", *argv)
    assert code == 0
    assert len(out.splitlines()) - 1 == rows  # minus the header line


def test_records_save_writes_csv(run):
    _, out, _ = run("records", "--member", "1", "--save")
    assert len(pd.read_csv(saved_path(out))) == 6


def test_sql_select_and_write_refused(run):
    code, out, _ = run("sql", "SELECT item_name FROM items ORDER BY item_name")
    assert code == 0 and out.split()[1:] == ["bread", "butter", "jam", "milk"]
    code, _, err = run("sql", "DELETE FROM items")
    assert code == 1 and "Only SELECT" in err


@pytest.mark.parametrize("name", ["top-items", "least-items", "members", "monthly", "daily",
                                  "basket-sizes", "repeat"])
def test_every_report_runs(run, name):
    assert run("report", name)[0] == 0


def test_report_save_names_the_file_after_the_report(run):
    _, out, _ = run("report", "top-items", "-k", "2", "--save")
    path = saved_path(out)
    assert path.name.startswith("report_top_items") and len(pd.read_csv(path)) == 2


# ---- algorithms -------------------------------------------------------------------
def test_also_bought_normalises_name_and_ranks(run):
    code, out, _ = run("also-bought", "  BREAD ")
    assert code == 0 and out.splitlines()[1].split()[0] == "butter"
    code, out, _ = run("also-bought", "milk", "--by", "count")
    assert code == 0 and "excess" in out.splitlines()[0]


def test_associations_counts_pairs_above_chance(run):
    # 5 pairs; bread+butter, bread+jam and butter+jam have lift 4/3, the two milk pairs 2/3.
    code, out, _ = run("associations", "--min-support", "1")
    assert code == 0
    assert out.splitlines()[1].split() == ["1", "5", "3", "2", "0.6"]


def test_unknown_item_is_an_error_not_an_empty_table(run):
    for argv in (["also-bought", "caviar"], ["recommend", "bread", "caviar"],
                 ["related", "caviar"], ["check-pair", "bread", "caviar"]):
        code, _, err = run(*argv)
        assert code == 1 and "Unknown item(s): caviar" in err


def test_pairs_itemsets_and_graph_commands(run):
    _, out, _ = run("pairs", "-k", "1")
    assert out.splitlines()[1].split()[:3] == ["bread", "butter", "3"]
    _, out, _ = run("itemsets", "--min-support", "3")
    assert "bread" in out and "butter" in out and "jam" not in out
    _, out, _ = run("check-pair", "bread", "butter")
    assert "co_baskets              3" in out
    assert "jam" in run("related", "milk", "--min-weight", "1", "--all-edges")[1]
    assert "jam" in run("related", "bread", "--min-weight", "1")[1]
    _, out, _ = run("graph-stats")
    assert out.splitlines()[1].split() == ["4", "5", "6", "0.8333", "3", "0.5"]
    assert run("recommend", "bread", "milk")[0] == 0
    assert run("hubs", "-k", "2")[0] == 0
    assert run("clusters", "--min-weight", "1")[0] == 0


# ---- CRUD ---------------------------------------------------------------------------
def test_add_then_view_basket(run):
    code, out, _ = run("add", "2", "2015-01-01", "Tea", "--quantity", "2")
    assert code == 0 and f"Saved in basket {tx(run, 2, '2015-01-01')}" in out
    _, out, _ = run("basket", tx(run, 2, "2015-01-01"))
    assert "tea" in out
    assert "tea" in run("also-bought", "bread")[1]  # a new process rebuilds the graph


def test_update_rename_move_and_remove(run):
    basket = tx(run, 3, "2015-02-15")
    assert run("set-quantity", basket, "milk", "5")[0] == 0
    assert "       5" in run("basket", basket)[1]
    assert run("rename", "jam", "strawberry jam")[0] == 0
    assert "strawberry jam" in run("records", "--member", "1")[1]
    assert run("move", basket, "2015-03-01")[0] == 0
    assert run("records", "--month", "3")[1].count("milk") == 1
    assert run("remove-item", basket, "milk")[0] == 0
    code, _, err = run("basket", basket)
    assert code == 1 and "No basket" in err  # last item removed, so the basket went too


def test_edit_conflicts_are_reported(run):
    code, _, err = run("rename", "jam", "bread")
    assert code == 1 and "error:" in err
    code, _, err = run("move", tx(run, 1, "2015-01-01"), "2015-01-02")
    assert code == 1 and "error:" in err


def test_delete_basket_needs_yes(run):
    basket = tx(run, 2, "2015-01-01")
    code, _, err = run("delete-basket", basket)
    assert code == 1 and "--yes" in err
    assert run("basket", basket)[0] == 0  # still there
    assert run("delete-basket", basket, "--yes")[0] == 0
    assert run("basket", basket)[0] == 1


# ---- charts and export -------------------------------------------------------------
def test_charts_and_exports(run):
    _, out, _ = run("charts", "--focus", "bread")
    assert out.count("saved ") == 5
    _, out, _ = run("export", "excel")
    assert saved_path(out).suffix == ".xlsx"
    _, out, _ = run("export", "csv")
    assert out.count("saved ") >= 9


def test_user_commands_work_on_an_empty_database(empty_cli):
    code, out, _ = empty_cli("user", "add", "Boss@Shop.test", "--role", "manager")
    assert code == 0 and "boss@shop.test as manager" in out
    code, token, _ = empty_cli("user", "token", "boss@shop.test")
    assert code == 0 and len(token) > 30
    assert empty_cli("user", "add", "boss@shop.test")[0] == 1          # duplicate email
    assert empty_cli("user", "token", "nobody@shop.test")[0] == 1      # unknown account
    assert empty_cli("user", "add", "not-an-email")[0] == 1


def test_seed_customers_after_import(empty_cli):
    empty_cli("import")
    code, out, _ = empty_cli("user", "seed-customers")
    assert code == 0 and "Created 3" in out
    assert "member3@example.com" in empty_cli("user", "list")[1]


# ---- manager commands added with sign-in, data fixes, deals and layout --------
def test_user_set_and_member_commands(run):
    run("user", "add", "s@shop.test", "--role", "customer", "--member", "2")
    code, out, _ = run("user", "set", "s@shop.test", "--unlink")
    assert code == 0 and "member=None" in out
    assert run("user", "member", "s@shop.test", "1")[1] == "s@shop.test is member 1."
    assert run("user", "member", "s@shop.test")[0] == 1                    # only one choice
    code, out, _ = run("user", "set", "s@shop.test", "--role", "staff", "--disable", "--new-email", "S2@Shop.test")
    assert code == 0 and "s2@shop.test: role=staff" in out and "active=False" in out
    assert run("user", "set", "nobody@shop.test", "--enable")[0] == 1
    assert run("user", "set", "s2@shop.test", "--enable", "--disable")[0] == 1
    audit = run("audit", "-k", "3")[1]
    assert "UPDATE_USER" in audit and "CLI" in audit


def test_issues_fix_and_discard(run):
    code, out, _ = run("issues")
    assert code == 0 and out.startswith("open 2, fixed 0, discarded 0")
    assert run("fix-row", "2", "4", "2015-09-09", "Eggs") == (0, "Added as basket 5.", "")
    assert run("fix-row", "2", "4", "2015-09-09", "eggs")[0] == 1          # already fixed
    assert run("discard-row", "1") == (0, "Discarded.", "")
    assert run("issues", "--status", "fixed")[1].startswith("open 0, fixed 1, discarded 1")
    assert "eggs" in run("basket", "5")[1]


def test_similar_items_and_merge(run):
    run("add", "5", "2015-03-01", "jams")
    assert "jams" in run("similar-items", "--min-similarity", "0.8")[1]
    assert run("merge", "jams", "jam")[0] == 1                              # needs --yes
    assert run("merge", "jams", "jam", "--yes") == (0, "Moved 1 basket lines.", "")
    assert run("merge", "jams", "jam", "--yes")[0] == 1                     # gone now


def test_deal_commands(run):
    # The tiny data spans 6 weeks, so no member is 180 days lapsed and no pair has 10 shared baskets:
    # suggestions are empty here (the engine itself is tested in test_deals.py).
    assert run("deals", "suggest", "--kind", "winback") == (0, "(no rows)", "")
    code, out, _ = run("deals", "publish", "bundle", "jam", "--trigger", "Bread", "--discount", "10")
    assert (code, out) == (0, "Published deal 1: Buy bread, get 10% off jam")
    assert run("deals", "publish", "bundle", "jam", "--trigger", "bread", "--discount", "10")[0] == 1  # already live
    assert run("deals", "publish", "bundle", "jam", "--discount", "10")[0] == 1      # bundle needs a trigger
    assert run("deals", "publish", "winback", "caviar", "--discount", "10")[0] == 1  # unknown item
    assert "Buy bread" in run("deals", "list")[1]
    assert "both bread and jam" in run("deals", "for-member", "1")[1]
    assert run("deals", "for-member", "99")[0] == 1
    assert run("deals", "set", "1", "--status", "ended") == (0, "Deal 1: ended, 10% off", "")
    assert run("deals", "set", "1")[0] == 1
    assert run("deals", "list")[1] == "(no rows)"


def test_layout_command(run):
    code, out, _ = run("layout", "--min-co", "2", "--min-lift", "1.0")
    assert code == 0 and "bread, butter" in out and "Anchors" in out and "Strongest pairs" in out
    assert run("layout", "--zone-size", "1")[0] == 1


def test_manager_commands_need_data(empty_cli):
    assert empty_cli("deals", "list")[0] == 1
    assert empty_cli("layout")[0] == 1
    assert empty_cli("audit")[0] == 0                                       # works on an empty database


def test_explain_and_member_commands(run):
    code, out, _ = run("explain", "SELECT * FROM transactions WHERE purchase_date >= '2015-01-02'")
    assert code == 0 and "idx_transactions_date" in out
    code, out, _ = run("member", "1")
    assert code == 0 and "2015-01-02" in out and "bread, butter, jam" in out
    assert run("member", "404")[0] == 1
