"""SQLite connection management, schema creation and bulk loading.

Uses the standard-library ``sqlite3`` module [R7]. Points worth knowing:
  * ``PRAGMA foreign_keys = ON`` must be set on every connection, otherwise
    SQLite silently ignores FOREIGN KEY constraints [R8].
  * All values are passed as ``?`` parameters, never formatted into the SQL
    string, which prevents SQL injection [R7].
  * ``executemany`` inside one transaction is far faster than row-by-row commits.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from .activity_logger import ActivityLogger


class DatabaseManager:
    def __init__(self, db_path: Path | str, schema_path: Path,
                 logger: ActivityLogger | None = None, check_same_thread: bool = True) -> None:
        self.db_path = db_path
        self.schema_path = Path(schema_path)
        self.logger = logger or ActivityLogger()
        # The web API opens one connection per request, but FastAPI may run the
        # dependency and the endpoint on different worker threads. Each
        # connection is still used by one request at a time, so the check can
        # be relaxed there [R7].
        self.check_same_thread = check_same_thread
        self._conn: sqlite3.Connection | None = None

    # ---- connection lifecycle ---------------------------------------------
    @property
    def connection(self) -> sqlite3.Connection:
        if self._conn is None:
            if str(self.db_path) != ":memory:":
                Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.db_path, check_same_thread=self.check_same_thread)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON")
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> DatabaseManager:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---- schema -----------------------------------------------------------
    def create_schema(self) -> None:
        self.connection.executescript(self.schema_path.read_text(encoding="utf-8"))
        self.logger.info("Database schema ensured")

    def reset(self) -> None:
        """Drop all data so the CSV can be re-imported from scratch."""
        with self.connection as conn:
            conn.executescript(
                "DROP TABLE IF EXISTS rejected_rows;"
                "DROP VIEW IF EXISTS v_basket_lines;"
                "DROP VIEW IF EXISTS v_member_profile;"
                "DROP TABLE IF EXISTS basket_items;"
                "DROP TABLE IF EXISTS transactions;"
                "DROP TABLE IF EXISTS items;"
                "DROP TABLE IF EXISTS members;"
            )
        self.create_schema()

    # ---- bulk load --------------------------------------------------------
    def load_clean_dataframe(self, clean: pd.DataFrame) -> int:
        """Insert cleaned rows (columns: member_id, date, item, quantity).

        Three passes: dimension tables first (members, items), then baskets,
        then the basket_items junction table, mapping natural keys to
        surrogate ids in memory with dictionaries (O(1) lookups).
        """
        conn = self.connection
        dates = clean["date"].dt.strftime("%Y-%m-%d")
        with conn:  # one transaction: commits on success, rolls back on error
            conn.executemany("INSERT OR IGNORE INTO members(member_id) VALUES (?)",
                             ((int(m),) for m in clean["member_id"].unique()))
            conn.executemany("INSERT OR IGNORE INTO items(item_name) VALUES (?)",
                             ((i,) for i in clean["item"].unique()))
            pairs = set(zip(clean["member_id"].astype(int), dates, strict=True))
            conn.executemany(
                "INSERT OR IGNORE INTO transactions(member_id, purchase_date) VALUES (?, ?)",
                sorted(pairs))

            item_ids = {r["item_name"]: r["item_id"] for r in conn.execute(
                "SELECT item_id, item_name FROM items")}
            tx_ids = {(r["member_id"], r["purchase_date"]): r["transaction_id"] for r in
                      conn.execute("SELECT transaction_id, member_id, purchase_date FROM transactions")}

            rows = (
                (tx_ids[(int(m), d)], item_ids[i], int(q))
                for m, d, i, q in zip(clean["member_id"], dates, clean["item"], clean["quantity"], strict=True)
            )
            conn.executemany(
                "INSERT INTO basket_items(transaction_id, item_id, quantity) VALUES (?, ?, ?) "
                "ON CONFLICT(transaction_id, item_id) DO UPDATE SET quantity = quantity + excluded.quantity",
                rows)
        self.logger.info(f"Inserted {len(clean):,} basket lines into {self.db_path}")
        return len(clean)

    def load_rejected(self, rejected: pd.DataFrame) -> int:
        """Store the rows the cleaner rejected (columns: data_cleaner.REJECTED_COLUMNS)."""
        if rejected.empty:
            return 0
        with self.connection as conn:
            conn.executemany(
                "INSERT INTO rejected_rows(line_no, member_raw, date_raw, item_raw, reason) VALUES (?, ?, ?, ?, ?)",
                ((int(r.line_no), str(r.member_raw), str(r.date_raw), str(r.item_raw), str(r.reason))
                 for r in rejected.itertuples(index=False)))
        self.logger.info(f"Kept {len(rejected):,} rejected rows for review")
        return len(rejected)
