"""Command-line menu (presentation layer).

The UI only gathers and validates input, calls ``BasketApplication`` and
prints results; it contains no SQL or analytics logic (separation of concerns
[R4]). Every action is logged, and invalid input is re-prompted rather than
crashing the program [R14].
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import pandas as pd

from .app import BasketApplication
from .repository import RecordNotFoundError

pd.set_option("display.width", 140)
pd.set_option("display.max_columns", 20)


class UserInterface:
    """``input_fn`` and ``output`` default to the keyboard and the screen. Tests
    pass a list of scripted answers and a function that records the output, so
    every menu path can be checked without a person typing (dependency injection [R5])."""

    def __init__(self, app: BasketApplication, input_fn: Callable[[str], str] = input,
                 output: Callable[[str], None] = print) -> None:
        self.app = app
        self.input = input_fn
        self.out = output
        self.last_result: pd.DataFrame | None = None
        self.last_name = "result"

    # ---- input helpers (validation loops) ------------------------------------
    def ask_text(self, prompt: str, required: bool = True) -> str | None:
        while True:
            value = self.input(f"{prompt}: ").strip()
            if value or not required:
                return value or None
            self.out("  Please enter a value.")

    def ask_int(self, prompt: str, required: bool = True, minimum: int | None = None,
                maximum: int | None = None) -> int | None:
        if minimum is not None and maximum is not None:
            rule = f" from {minimum} to {maximum}"
        elif minimum is not None:
            rule = f" >= {minimum}"
        else:
            rule = ""
        while True:
            raw = self.input(f"{prompt}: ").strip()
            if not raw and not required:
                return None
            try:
                value = int(raw)
                if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
                    raise ValueError
                return value
            except ValueError:
                self.out(f"  Please enter a whole number{rule}.")

    def ask_date(self, prompt: str, required: bool = True) -> str | None:
        while True:
            raw = self.input(f"{prompt} (YYYY-MM-DD): ").strip()
            if not raw and not required:
                return None
            try:
                return date.fromisoformat(raw).isoformat()
            except ValueError:
                self.out("  Invalid date. Example: 2015-07-21")

    def show(self, df: pd.DataFrame, name: str, rows: int = 25) -> None:
        self.last_result, self.last_name = df, name
        if df.empty:
            self.out("  (no rows)")
        else:
            self.out(df.head(rows).to_string(index=False))
            if len(df) > rows:
                self.out(f"  ... {len(df) - rows} more rows (export to see all)")

    # ---- menu ----------------------------------------------------------------
    MENU = """
=========== Supermarket Basket Analytics ===========
 1  Load / refresh dataset from CSV
 2  View cleaned records
 3  Summary statistics
 4  Filter records
 5  Run a SQL SELECT query
 6  Add / update / delete records (CRUD)
 7  Analytics reports
 8  Algorithms (graph, heap, Apriori)
 9  Generate charts
10  Export last result / full report
 0  Exit
===================================================="""

    def run(self) -> None:
        actions = {"1": self.load, "2": self.view, "3": self.summary, "4": self.filter,
                   "5": self.sql, "6": self.crud, "7": self.reports, "8": self.algorithms,
                   "9": self.charts, "10": self.export}
        while True:
            self.out(self.MENU)
            choice = self.input("Choose an option: ").strip()
            if choice == "0":
                self.app.logger.action("EXIT")
                break
            action = actions.get(choice)
            if action is None:
                self.out("  Unknown option, try again.")
                continue
            if choice not in {"1"} and not self.app.has_data():
                self.out("  The database is empty: load the dataset first (option 1).")
                continue
            self.app.logger.action(f"MENU {choice} {action.__name__}")
            try:
                action()
            except (ValueError, RecordNotFoundError, FileNotFoundError) as exc:
                self.out(f"  Error: {exc}")
                self.app.logger.warning(f"{action.__name__}: {exc}")

    # ---- actions -------------------------------------------------------------
    def load(self) -> None:
        report = self.app.import_csv()
        self.out("  Import complete. Cleaning report:")
        for key, value in report.as_dict().items():
            self.out(f"    {key:<24}{value}")

    def view(self) -> None:
        n = self.ask_int("How many rows", minimum=1)
        self.show(self.app.repo.filter_lines(limit=n), "records", rows=n or 25)

    def summary(self) -> None:
        self.show(self.app.analytics.overview(), "overview")

    def filter(self) -> None:
        self.out("  Leave any criterion blank to skip it.")
        df = self.app.repo.filter_lines(
            member_id=self.ask_int("Member number", required=False),
            item=self.ask_text("Item contains", required=False),
            start=self.ask_date("From date", required=False),
            end=self.ask_date("To date", required=False),
            month=self.ask_int("Month (1-12, any year)", required=False, minimum=1, maximum=12),
            year=self.ask_int("Year", required=False, minimum=1900),
            min_size=self.ask_int("Min basket size", required=False, minimum=1),
            max_size=self.ask_int("Max basket size", required=False, minimum=1),
            limit=None)
        self.show(df, "filtered_records")

    def sql(self) -> None:
        self.out("  Tables: members, items, transactions, basket_items; view: v_basket_lines")
        self.show(self.app.repo.run_select(self.ask_text("SQL")), "sql_query")

    def crud(self) -> None:
        self.out(" a) add item to basket  b) update quantity  c) rename item\n"
              " d) change basket date  e) delete item from basket  f) delete basket  g) view basket")
        op = (self.ask_text("Choice") or "").lower()
        app, repo = self.app, self.app.repo  # edits go through app, which keeps the graph in step
        if op == "a":
            tx = app.add_item(self.ask_int("Member number", minimum=1), self.ask_date("Date"),
                              self.ask_text("Item"), self.ask_int("Quantity", minimum=1))
            self.out(f"  Saved in basket {tx}.")
        elif op == "b":
            app.update_quantity(self.ask_int("Transaction id"), self.ask_text("Item"),
                                 self.ask_int("New quantity", minimum=1))
        elif op == "c":
            app.rename_item(self.ask_text("Current name"), self.ask_text("New name"))
        elif op == "d":
            app.move_basket_date(self.ask_int("Transaction id"), self.ask_date("New date"))
        elif op == "e":
            app.delete_item(self.ask_int("Transaction id"), self.ask_text("Item"))
        elif op == "f":
            tx = self.ask_int("Transaction id")
            self.show(repo.get_basket(tx), "basket")
            if (self.ask_text("Type DELETE to confirm") or "") == "DELETE":
                app.delete_basket(tx)
        elif op == "g":
            self.show(repo.get_basket(self.ask_int("Transaction id")), "basket")
            return
        else:
            self.out("  Unknown choice.")
            return
        self.out("  Done.")

    def reports(self) -> None:
        self.out(" a) most frequent items  b) least frequent  c) most active members\n"
              " d) monthly activity  e) daily activity  f) basket sizes  g) repeat purchases")
        op = (self.ask_text("Choice") or "").lower()
        an, k = self.app.analytics, self.app.config.top_k
        table = {"a": lambda: an.most_frequent_items(k), "b": lambda: an.least_frequent_items(k),
                 "c": lambda: an.most_active_members(k), "d": lambda: an.activity("month"),
                 "e": lambda: an.activity("day"), "f": an.basket_size_distribution,
                 "g": lambda: an.repeat_purchase_rate(k)}.get(op)
        if table:
            self.show(table(), f"report_{op}")

    def algorithms(self) -> None:
        self.out(" a) also bought with item      b) recommend for several items\n"
              " c) top-k product pairs (heap) d) frequent bundles (Apriori)\n"
              " e) are two items co-purchased? f) related items (BFS)\n"
              " g) hub items (degree)         h) product clusters (DFS)\n"
              " i) strongest associations: pairs bought together most above chance")
        op = (self.ask_text("Choice") or "").lower()
        alg, cfg = self.app.algorithms, self.app.config
        if op == "a":  # ranked by excess: shared baskets above chance, not popularity
            self.show(alg.also_bought(self.ask_text("Item"), cfg.top_k), "also_bought")
        elif op == "b":
            items = [s for s in (self.ask_text("Items (comma separated)") or "").split(",") if s.strip()]
            self.show(alg.recommend(items, cfg.top_k), "recommendations")
        elif op == "c":
            self.show(alg.top_pairs(cfg.top_k, cfg.min_pair_support), "top_pairs")
        elif op == "d":
            self.show(alg.frequent_itemsets(cfg.min_itemset_support, cfg.max_itemset_size, cfg.top_k),
                      "frequent_itemsets")
        elif op == "e":
            for k, v in alg.pair_check(self.ask_text("Item A"), self.ask_text("Item B"),
                                       cfg.min_pair_support).items():
                self.out(f"    {k:<24}{v}")
        elif op == "f":
            # Above-chance links only: the full graph joins almost every item within two hops.
            self.show(alg.related_items_bfs(self.ask_text("Start item"), 2, cfg.related_min_weight), "bfs")
        elif op == "g":
            self.show(alg.hub_items(cfg.top_k), "hub_items")
        elif op == "h":
            self.show(alg.product_clusters(self.ask_int("Min edge weight", minimum=1)), "clusters")
        elif op == "i":
            self.show(alg.association_summary(cfg.min_pair_support), "association_summary")
            self.show(alg.top_pairs(cfg.top_k, cfg.min_pair_support, by="excess"), "strongest_pairs")
        self.out(f"  timings: { {k: round(v, 4) for k, v in alg.timings.items()} }")

    def charts(self) -> None:
        focus = self.ask_text("Focus network on item (blank = whole graph)", required=False)
        for path in self.app.generate_all_charts(focus_item=focus):
            self.out(f"  saved {path}")

    def export(self) -> None:
        self.out(" a) last result to CSV   b) full report to Excel   c) full report to CSV files")
        op = (self.ask_text("Choice") or "").lower()
        if op == "a":
            if self.last_result is None:
                self.out("  Nothing to export yet.")
                return
            self.out(f"  saved {self.app.exporter.to_csv(self.last_result, self.last_name)}")
        elif op == "b":
            self.out(f"  saved {self.app.exporter.to_excel(self.app.full_report(), 'basket_report')}")
        elif op == "c":
            for name, df in self.app.full_report().items():
                self.out(f"  saved {self.app.exporter.to_csv(df, name)}")
