"""Composition root: creates every service once and wires them together.

Keeping object construction in one place means the UI (CLI today, maybe
Streamlit later) depends on a single ``BasketApplication`` object, and tests
can build one against an in-memory database [R5][R12]. The "composition
root" idea is from Seemann [R35].
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .activity_logger import ActivityLogger
from .algorithm_service import AlgorithmService
from .analytics import BasketAnalytics
from .config import AppConfig
from .data_cleaner import CleaningReport, DataCleaner
from .data_loader import DataLoader
from .database import DatabaseManager
from .exporter import ReportExporter
from .repository import BasketRepository
from .visualisation import VisualisationService


class BasketApplication:
    def __init__(self, config: AppConfig, db_path: str | Path | None = None) -> None:
        config.ensure_output_dirs()
        self.config = config
        self.logger = ActivityLogger(config.log_file)
        self.db = DatabaseManager(db_path or config.database, config.schema, self.logger)
        self.db.create_schema()
        self.repo = BasketRepository(self.db, self.logger)
        self.analytics = BasketAnalytics(self.repo)
        self.algorithms = AlgorithmService(self.repo, self.logger)
        self.charts = VisualisationService(config.chart_dir)
        self.exporter = ReportExporter(config.export_dir, self.logger)
        self.last_cleaning_report: CleaningReport | None = None

    def import_csv(self, csv_path: Path | None = None) -> CleaningReport:
        """Load -> clean -> (re)create tables -> insert. Idempotent: safe to re-run."""
        raw = DataLoader(csv_path or self.config.raw_csv, self.logger).load()
        cleaner = DataCleaner(self.config.date_format, self.config.duplicate_policy, logger=self.logger)
        clean, report = cleaner.clean(raw)
        self.db.reset()
        self.db.load_clean_dataframe(clean)
        self.db.load_rejected(cleaner.rejected)
        self.repo.restore_account_members()
        self.algorithms.invalidate()
        self.last_cleaning_report = report
        return report

    # ---- edits that keep the co-occurrence graph in step ------------------------
    # Each edit reads the basket's item set before and after the database change
    # and applies only that difference to the graph (O(b^2)), rather than
    # throwing the graph away and rebuilding it from every basket.
    # Quantity and date changes do not touch the graph: it counts baskets
    # containing each item, and ignores how many units and on which day.
    def add_item(self, member_id: int, purchase_date: str, item: str, quantity: int = 1) -> int:
        before_tx = self.repo.find_transaction_id(member_id, self.repo.normalise_date(purchase_date))
        before = self.repo.basket_item_names(before_tx)
        tx = self.repo.add_basket_item(member_id, purchase_date, item, quantity)
        self.algorithms.sync_basket(before, self.repo.basket_item_names(tx))
        return tx

    def update_quantity(self, transaction_id: int, item: str, quantity: int) -> None:
        self.repo.update_quantity(transaction_id, item, quantity)

    def move_basket_date(self, transaction_id: int, new_date: str) -> None:
        self.repo.move_basket_date(transaction_id, new_date)

    def rename_item(self, old_name: str, new_name: str) -> None:
        self.repo.rename_item(old_name, new_name)
        self.algorithms.sync_rename(old_name, new_name)

    def delete_item(self, transaction_id: int, item: str) -> None:
        before = self.repo.basket_item_names(transaction_id)
        self.repo.delete_basket_item(transaction_id, item)
        self.algorithms.sync_basket(before, self.repo.basket_item_names(transaction_id))

    def delete_basket(self, transaction_id: int) -> None:
        before = self.repo.basket_item_names(transaction_id)
        self.repo.delete_basket(transaction_id)
        self.algorithms.sync_basket(before, set())

    def has_data(self) -> bool:
        return self.repo.counts()["baskets"] > 0

    def generate_all_charts(self, focus_item: str | None = None) -> list[Path]:
        k = self.config.top_k
        return [
            self.charts.bar_top_items(self.analytics.most_frequent_items(k)),
            self.charts.bar_active_members(self.analytics.most_active_members(k)),
            self.charts.line_activity(self.analytics.activity("month"), "month"),
            self.charts.hist_basket_sizes(self.repo.basket_sizes()["basket_size"]),
            self.charts.network(self.algorithms.graph, self.config.graph_chart_edges, focus_item=focus_item),
        ]

    def full_report(self) -> dict[str, pd.DataFrame]:
        k, cfg = self.config.top_k, self.config
        sheets = {
            "overview": self.analytics.overview(),
            "top_items": self.analytics.most_frequent_items(k),
            "least_items": self.analytics.least_frequent_items(k),
            "active_members": self.analytics.most_active_members(k),
            "monthly_activity": self.analytics.activity("month"),
            "basket_sizes": self.analytics.basket_size_distribution(),
            "top_pairs_graph": self.algorithms.top_pairs(k, cfg.min_pair_support),
            "strongest_pairs": self.algorithms.top_pairs(k, cfg.min_pair_support, by="excess"),
            "association_summary": self.algorithms.association_summary(cfg.min_pair_support),
            "top_pairs_sql": self.repo.sql_top_pairs(k),
            "frequent_itemsets": self.algorithms.frequent_itemsets(cfg.min_itemset_support, cfg.max_itemset_size, k),
            "hub_items": self.algorithms.hub_items(k),
        }
        if self.last_cleaning_report:
            sheets["cleaning_report"] = pd.DataFrame(
                list(self.last_cleaning_report.as_dict().items()), columns=["step", "value"])
        return sheets

    def close(self) -> None:
        self.db.close()
