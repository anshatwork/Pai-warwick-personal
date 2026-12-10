"""Data-access layer: every SQL statement the application runs lives here.

This is the *Repository pattern* [R12]: the rest of the code asks for
"baskets for member 1808" instead of writing SQL, so the storage engine could
change (SQLite -> PostgreSQL) without touching analytics or UI code.

All queries use ``?`` placeholders [R7]. Results are returned as pandas
DataFrames (``pd.read_sql_query``) so they can be shown, charted or exported.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

import pandas as pd

from .activity_logger import ActivityLogger
from .data_cleaner import DataCleaner
from .database import DatabaseManager


class RecordNotFoundError(LookupError):
    pass


class RecordConflictError(ValueError):
    """An edit would break a UNIQUE rule, e.g. two baskets for one member on
    one date. Subclasses ValueError so the CLI's existing handler shows it."""


class BasketRepository:
    def __init__(self, db: DatabaseManager, logger: ActivityLogger | None = None) -> None:
        self.db = db
        self.logger = logger or ActivityLogger()

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.connection

    def _df(self, sql: str, params: tuple | list = ()) -> pd.DataFrame:
        return pd.read_sql_query(sql, self.conn, params=params)

    # =====================================================================
    # READ / SEARCH
    # =====================================================================
    # Basket size of the row's basket, found through the basket_items primary
    # key (transaction_id, item_id): O(log n + b) per basket, no full scan.
    _BASKET_SIZE = "(SELECT COUNT(*) FROM basket_items s WHERE s.transaction_id = t.transaction_id)"

    @classmethod
    def _where(cls, member_id: int | None = None, item: str | None = None,
               start: date | str | None = None, end: date | str | None = None,
               min_size: int | None = None, max_size: int | None = None,
               month: int | None = None, year: int | None = None) -> tuple[str, list]:
        """Build a WHERE clause over transactions t / basket_items bi.

        Every condition is written so SQLite can use an index ("sargable"):
          member      t.member_id = ?            -> UNIQUE(member_id, purchase_date) index
          date range  t.purchase_date >= / <= ?  -> idx_transactions_date
          year        a date range, not strftime('%Y', ...) = ?, which hides the column
          month       substr(t.purchase_date, 6, 2) = ?  -> idx_transactions_month,
                      an index on that exact expression
          item        bi.item_id IN (item ids whose name matches) -> idx_basket_items_item;
                      the LIKE '%text%' only scans the small items table
        Basket size has no index (it is computed per basket), so a size-only
        filter still reads every basket once.
        The clause is assembled from fixed fragments; user values only ever
        go into the parameter list, so this is injection-safe [R7].
        """
        conditions: list[tuple[str, list]] = []  # (SQL fragment, its parameters)
        if member_id is not None:
            conditions.append(("t.member_id = ?", [int(member_id)]))
        if item:
            conditions.append(("bi.item_id IN (SELECT item_id FROM items WHERE item_name LIKE ?)",
                               [f"%{DataCleaner.normalise_item(item)}%"]))
        if start:
            conditions.append(("t.purchase_date >= ?", [str(start)]))
        if end:
            conditions.append(("t.purchase_date <= ?", [str(end)]))
        if year is not None:
            conditions.append(("t.purchase_date >= ? AND t.purchase_date < ?",
                               [f"{int(year):04d}-01-01", f"{int(year) + 1:04d}-01-01"]))
        if month is not None:
            conditions.append(("substr(t.purchase_date, 6, 2) = ?", [f"{int(month):02d}"]))
        if min_size is not None:
            conditions.append((f"{cls._BASKET_SIZE} >= ?", [int(min_size)]))
        if max_size is not None:
            conditions.append((f"{cls._BASKET_SIZE} <= ?", [int(max_size)]))
        clauses = [sql for sql, _ in conditions]
        params = [value for _, values in conditions for value in values]
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params

    def filter_lines(self, member_id: int | None = None, item: str | None = None,
                     start: date | str | None = None, end: date | str | None = None,
                     min_size: int | None = None, max_size: int | None = None,
                     month: int | None = None, year: int | None = None,
                     limit: int | None = 1000, offset: int = 0) -> pd.DataFrame:
        """Filter basket lines by any combination of criteria, one page at a time.

        Returns the same columns as the v_basket_lines view, but queries the
        tables directly: the view computes basket_size with a window function
        over *every* line first, so no filter on it could use an index."""
        where, params = self._where(member_id, item, start, end, min_size, max_size, month, year)
        sql = (f"SELECT t.transaction_id, t.member_id, t.purchase_date, i.item_name, bi.quantity, "
               f"{self._BASKET_SIZE} AS basket_size "
               "FROM transactions t "
               "JOIN basket_items bi ON bi.transaction_id = t.transaction_id "
               "JOIN items i ON i.item_id = bi.item_id" + where)
        # transaction_id breaks ties so every page has a stable, repeatable order.
        sql += " ORDER BY t.purchase_date, t.member_id, t.transaction_id, i.item_name"
        if limit or offset:
            sql += " LIMIT ? OFFSET ?"  # SQLite needs a LIMIT before OFFSET; -1 means no limit
            params += [int(limit) if limit else -1, int(offset)]
        return self._df(sql, params)

    def count_lines(self, **filters) -> int:
        """Number of lines matching the same filters as filter_lines (for paging)."""
        where, params = self._where(**filters)
        sql = ("SELECT COUNT(*) FROM transactions t "
               f"JOIN basket_items bi ON bi.transaction_id = t.transaction_id{where}")
        return int(self.conn.execute(sql, params).fetchone()[0])

    def get_basket(self, transaction_id: int) -> pd.DataFrame:
        df = self._df("SELECT * FROM v_basket_lines WHERE transaction_id = ?", (int(transaction_id),))
        if df.empty:
            raise RecordNotFoundError(f"No basket with transaction_id={transaction_id}")
        return df

    @staticmethod
    def normalise_date(value: date | str) -> str:
        """The stored form, 'YYYY-MM-DD'. Only ISO dates are accepted: a string
        like '01-02-2015' is rejected rather than guessed, because the CSV is
        day-first but a general parser reads it month-first (2015-01-02)."""
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        try:
            return date.fromisoformat(str(value).strip()).isoformat()
        except ValueError:
            raise ValueError(f"Dates must be YYYY-MM-DD, got '{value}'") from None

    @staticmethod
    def _member(member_id: int) -> int:
        """Member numbers are positive whole numbers, as the cleaner requires."""
        value = int(member_id)
        if value < 1:
            raise ValueError(f"Member number must be a positive whole number, got {member_id}")
        return value

    def find_transaction_id(self, member_id: int, purchase_date: str) -> int | None:
        row = self.conn.execute(
            "SELECT transaction_id FROM transactions WHERE member_id = ? AND purchase_date = ?",
            (int(member_id), str(purchase_date))).fetchone()
        return None if row is None else int(row["transaction_id"])

    def all_baskets(self) -> dict[int, set[str]]:
        """transaction_id -> set of item names. Feeds the graph/Apriori algorithms."""
        baskets: dict[int, set[str]] = {}
        for tx, name in self.conn.execute(
                "SELECT bi.transaction_id, i.item_name FROM basket_items bi "
                "JOIN items i ON i.item_id = bi.item_id"):
            baskets.setdefault(tx, set()).add(name)
        return baskets

    def member_profile(self, member_id: int) -> pd.DataFrame:
        """One member's derived facts from v_member_profile, plus their most
        bought items. Raises RecordNotFoundError for an unknown member."""
        profile = self._df("SELECT * FROM v_member_profile WHERE member_id = ?", (int(member_id),))
        if profile.empty:
            raise RecordNotFoundError(f"No member {member_id}")
        favourites = self._df(
            """SELECT i.item_name FROM basket_items bi
               JOIN transactions t ON t.transaction_id = bi.transaction_id
               JOIN items i ON i.item_id = bi.item_id
               WHERE t.member_id = ?
               GROUP BY i.item_id ORDER BY COUNT(*) DESC, i.item_name LIMIT 3""", (int(member_id),))
        profile["top_items"] = ", ".join(favourites["item_name"])
        return profile

    def item_names(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT item_name FROM items ORDER BY item_name")]

    def search_item_names(self, text: str, limit: int = 10) -> list[str]:
        """Item names containing ``text``; names that start with it come first
        (for a search box). %, _ and \\ in the text are matched literally."""
        text = DataCleaner.normalise_item(text)
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self.conn.execute(
            r"""SELECT item_name FROM items
                WHERE item_name LIKE ? ESCAPE '\'
                ORDER BY item_name NOT LIKE ? ESCAPE '\', item_name
                LIMIT ?""",
            (f"%{escaped}%", f"{escaped}%", int(limit)))
        return [r[0] for r in rows]

    @staticmethod
    def _single_select(sql: str) -> str:
        stripped = sql.strip().rstrip(";")
        if ";" in stripped:
            raise ValueError("Only a single statement is allowed")
        if not stripped.lower().startswith(("select", "with")):
            raise ValueError("Only SELECT / WITH queries are allowed here")
        return stripped

    def explain(self, sql: str, params: tuple | list = ()) -> pd.DataFrame:
        """SQLite's plan for a SELECT, without running it: one row per step,
        e.g. 'SEARCH t USING INDEX idx_transactions_date (purchase_date>?)'
        (index used) or 'SCAN bi' (every row read) [R7]."""
        stripped = self._single_select(sql)
        try:
            rows = self.conn.execute("EXPLAIN QUERY PLAN " + stripped, list(params)).fetchall()
        except sqlite3.Error as exc:
            raise ValueError(f"Query failed: {exc}") from exc
        return pd.DataFrame([(r[0], r[1], r[3]) for r in rows], columns=["id", "parent", "detail"])

    def filter_plan(self, **filters) -> pd.DataFrame:
        """The plan filter_lines would use for these filters (for the report)."""
        where, params = self._where(**filters)
        return self.explain("SELECT * FROM transactions t "
                            "JOIN basket_items bi ON bi.transaction_id = t.transaction_id" + where, params)

    def run_select(self, sql: str, params: tuple = ()) -> pd.DataFrame:
        """Run a user-supplied *read-only* query.

        ``PRAGMA query_only`` makes SQLite itself reject any write, which is a
        stronger guard than checking the text of the query [R7].
        """
        stripped = self._single_select(sql)
        self.conn.execute("PRAGMA query_only = ON")
        try:
            return self._df(stripped, params)
        except (pd.errors.DatabaseError, sqlite3.Error) as exc:
            raise ValueError(f"Query failed: {exc}") from exc
        finally:
            self.conn.execute("PRAGMA query_only = OFF")

    # =====================================================================
    # SUMMARY QUERIES
    # =====================================================================
    def counts(self) -> dict[str, int]:
        row = self.conn.execute(
            """SELECT (SELECT COALESCE(SUM(quantity), 0) FROM basket_items) AS total_records,
                      (SELECT COUNT(*) FROM basket_items)          AS basket_lines,
                      (SELECT COUNT(*) FROM members)               AS unique_members,
                      (SELECT COUNT(*) FROM items)                 AS unique_items,
                      (SELECT COUNT(*) FROM transactions)          AS baskets""").fetchone()
        return dict(row)

    def item_frequencies(self, ascending: bool = False, limit: int | None = None) -> pd.DataFrame:
        sql = f"""SELECT i.item_name,
                         COUNT(DISTINCT bi.transaction_id) AS baskets_containing,
                         SUM(bi.quantity)                  AS units
                  FROM basket_items bi JOIN items i ON i.item_id = bi.item_id
                  GROUP BY i.item_id
                  ORDER BY baskets_containing {'ASC' if ascending else 'DESC'}, i.item_name"""
        return self._df(sql + (" LIMIT ?" if limit else ""), (limit,) if limit else ())

    def member_activity(self, limit: int | None = None) -> pd.DataFrame:
        sql = """SELECT t.member_id,
                        COUNT(DISTINCT t.transaction_id) AS baskets,
                        SUM(bi.quantity)                 AS items_purchased
                 FROM transactions t JOIN basket_items bi ON bi.transaction_id = t.transaction_id
                 GROUP BY t.member_id
                 ORDER BY baskets DESC, items_purchased DESC, t.member_id"""
        return self._df(sql + (" LIMIT ?" if limit else ""), (limit,) if limit else ())

    def activity_over_time(self, period: str = "month") -> pd.DataFrame:
        fmt = {"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}[period]
        return self._df(
            f"""SELECT strftime('{fmt}', purchase_date) AS period,
                       COUNT(*) AS baskets
                FROM transactions GROUP BY period ORDER BY period""")

    def basket_sizes(self) -> pd.DataFrame:
        return self._df(
            """SELECT transaction_id, member_id, purchase_date, COUNT(*) AS basket_size
               FROM basket_items JOIN transactions USING (transaction_id)
               GROUP BY transaction_id""")

    def sql_top_pairs(self, limit: int = 10) -> pd.DataFrame:
        """Pure-SQL self-join version of 'items bought together'.

        Kept as a baseline to compare against the graph algorithm in the
        report: the self-join is O(sum of b^2) every time it runs, while the
        graph pays that cost once at build time.
        """
        return self._df(
            # x.item_id < y.item_id counts each pair once; MIN/MAX then name it
            # alphabetically, like the graph, instead of in item-ID (insertion) order.
            """SELECT MIN(a.item_name, b.item_name) AS item_a, MAX(a.item_name, b.item_name) AS item_b,
                      COUNT(*) AS baskets
               FROM basket_items x
               JOIN basket_items y ON x.transaction_id = y.transaction_id AND x.item_id < y.item_id
               JOIN items a ON a.item_id = x.item_id
               JOIN items b ON b.item_id = y.item_id
               GROUP BY x.item_id, y.item_id
               ORDER BY baskets DESC, item_a, item_b LIMIT ?""", (limit,))

    # =====================================================================
    # CREATE / UPDATE / DELETE
    # =====================================================================
    def _item_id(self, name: str, create: bool = False) -> int:
        name = DataCleaner.normalise_item(name)
        if not name:
            raise ValueError("Item name cannot be empty")
        if create:
            self.conn.execute("INSERT OR IGNORE INTO items(item_name) VALUES (?)", (name,))
        row = self.conn.execute("SELECT item_id FROM items WHERE item_name = ?", (name,)).fetchone()
        if row is None:
            raise RecordNotFoundError(f"Unknown item '{name}'")
        return int(row["item_id"])

    def add_basket_item(self, member_id: int, purchase_date: str, item: str, quantity: int = 1) -> int:
        """Add an item to a member's basket for a date (creating member/basket if needed).

        Returns the transaction_id. Adding an item already in the basket
        increases its quantity (UPSERT) [R7].
        """
        if quantity < 1:
            raise ValueError("Quantity must be at least 1")
        member_id = self._member(member_id)
        purchase_date = self.normalise_date(purchase_date)
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO members(member_id) VALUES (?)", (int(member_id),))
            self.conn.execute(
                "INSERT OR IGNORE INTO transactions(member_id, purchase_date) VALUES (?, ?)",
                (int(member_id), purchase_date))
            tx = self.find_transaction_id(member_id, purchase_date)
            item_id = self._item_id(item, create=True)
            self.conn.execute(
                "INSERT INTO basket_items(transaction_id, item_id, quantity) VALUES (?, ?, ?) "
                "ON CONFLICT(transaction_id, item_id) DO UPDATE SET quantity = quantity + excluded.quantity",
                (tx, item_id, int(quantity)))
        self.logger.action(f"ADD item='{item}' qty={quantity} member={member_id} date={purchase_date}")
        return tx

    def update_quantity(self, transaction_id: int, item: str, quantity: int) -> None:
        if quantity < 1:
            raise ValueError("Quantity must be at least 1 (delete the line instead)")
        with self.conn:
            cur = self.conn.execute(
                "UPDATE basket_items SET quantity = ? WHERE transaction_id = ? AND item_id = ?",
                (int(quantity), int(transaction_id), self._item_id(item)))
        if cur.rowcount == 0:
            raise RecordNotFoundError("That item is not in that basket")
        self.logger.action(f"UPDATE tx={transaction_id} item='{item}' qty={quantity}")

    def rename_item(self, old_name: str, new_name: str) -> None:
        """Fix an inconsistent product name everywhere at once (one row in `items`)."""
        new_name = DataCleaner.normalise_item(new_name)
        if not new_name:
            raise ValueError("Item name cannot be empty")
        try:
            with self.conn:
                self.conn.execute("UPDATE items SET item_name = ? WHERE item_id = ?",
                                  (new_name, self._item_id(old_name)))
        except sqlite3.IntegrityError as exc:
            raise RecordConflictError(f"An item called '{new_name}' already exists") from exc
        self.logger.action(f"RENAME item '{old_name}' -> '{new_name}'")

    def move_basket_date(self, transaction_id: int, new_date: str) -> None:
        new_date = self.normalise_date(new_date)
        try:
            with self.conn:
                cur = self.conn.execute("UPDATE transactions SET purchase_date = ? WHERE transaction_id = ?",
                                        (new_date, int(transaction_id)))
        except sqlite3.IntegrityError as exc:
            raise RecordConflictError(
                f"That member already has a basket on {new_date}; edit that basket instead") from exc
        if cur.rowcount == 0:
            raise RecordNotFoundError(f"No basket with transaction_id={transaction_id}")
        self.logger.action(f"UPDATE tx={transaction_id} date -> {new_date}")

    def delete_basket_item(self, transaction_id: int, item: str) -> None:
        with self.conn:
            cur = self.conn.execute("DELETE FROM basket_items WHERE transaction_id = ? AND item_id = ?",
                                    (int(transaction_id), self._item_id(item)))
            if cur.rowcount == 0:
                raise RecordNotFoundError("That item is not in that basket")
            # An emptied basket, and a member left with no baskets, are removed by
            # the triggers in sql/schema.sql.
        self.logger.action(f"DELETE item='{item}' from tx={transaction_id}")

    def delete_basket(self, transaction_id: int) -> None:
        # basket_items rows go via ON DELETE CASCADE [R8]; a member left with no
        # baskets goes via the trg_drop_member_without_baskets trigger.
        with self.conn:
            cur = self.conn.execute("DELETE FROM transactions WHERE transaction_id = ?",
                                    (int(transaction_id),))
        if cur.rowcount == 0:
            raise RecordNotFoundError(f"No basket with transaction_id={transaction_id}")
        self.logger.action(f"DELETE basket tx={transaction_id}")
