"""Clean, validate and prepare raw basket rows.

Steps (each is a separate method so it can be unit-tested on its own):
  1. trim whitespace, drop rows with missing required values      [R16]
  2. validate Member_number is a positive integer
  3. standardise item names (case, spacing, optional alias map)
  4. parse dates with an explicit format, falling back to day-first [R17]
  5. resolve repeated member-date-item rows (configurable policy)
  6. build a basket identifier from Member_number + Date

Duplicate policy (the brief asks you to explain this choice):
  The dataset has no quantity column, so a repeated (member, date, item) row is
  ambiguous: it could be a double entry, or the same product bought twice.
  * ``aggregate`` keeps one row and records ``quantity`` = number of repeats, so
    no information is thrown away and either reading can be recovered later.
  * ``drop`` keeps one row with ``quantity`` = 1 (treat repeats as errors).
  For co-occurrence analysis both give the same result, because a basket is
  treated as a *set* of items.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import pandas as pd

from .activity_logger import ActivityLogger

_WHITESPACE = re.compile(r"\s+")
REJECTED_COLUMNS = ["line_no", "member_raw", "date_raw", "item_raw", "reason"]


@dataclass
class CleaningReport:
    rows_in: int = 0
    missing_dropped: int = 0
    invalid_member_dropped: int = 0
    invalid_date_dropped: int = 0
    exact_duplicate_rows: int = 0
    rows_out: int = 0
    policy: str = "aggregate"

    def as_dict(self) -> dict:
        return asdict(self)


class DataCleaner:
    def __init__(self, date_format: str = "%d-%m-%Y", duplicate_policy: str = "aggregate",
                 item_aliases: dict[str, str] | None = None,
                 logger: ActivityLogger | None = None) -> None:
        if duplicate_policy not in {"aggregate", "drop"}:
            raise ValueError("duplicate_policy must be 'aggregate' or 'drop'")
        self.date_format = date_format
        self.duplicate_policy = duplicate_policy
        # Optional manual mapping for spelling variants, e.g. {"yoghurt": "yogurt"}.
        self.item_aliases = {self.normalise_item(k): self.normalise_item(v)
                             for k, v in (item_aliases or {}).items()}
        self.logger = logger or ActivityLogger()
        # Rows the last clean() dropped, with why, so a manager can repair them
        # instead of losing them (docs/ROLES_LOGIN_DEALS.md section 3).
        self.rejected = pd.DataFrame(columns=REJECTED_COLUMNS)

    # ---- public API -------------------------------------------------------
    def clean(self, raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
        report = CleaningReport(rows_in=len(raw), policy=self.duplicate_policy)
        df = raw.copy()
        # CSV line number: the default 0-based index, +1 for the header, +1 to count from 1.
        df["line_no"] = range(2, len(df) + 2)
        self._rejects: list[pd.DataFrame] = []

        df = self._drop_missing(df, report)
        df = self._clean_members(df, report)
        df["item"] = df["itemDescription"].map(self.normalise_item)
        df["item"] = df["item"].replace(self.item_aliases)
        df = df[df["item"] != ""]
        df = self._parse_dates(df, report)
        df = self._resolve_duplicates(df, report)

        self.rejected = (pd.concat(self._rejects, ignore_index=True) if self._rejects
                         else pd.DataFrame(columns=REJECTED_COLUMNS))
        df["basket_id"] = df["member_id"].astype(str) + "_" + df["date"].dt.strftime("%Y-%m-%d")
        df = df.sort_values(["date", "member_id", "item"]).reset_index(drop=True)
        report.rows_out = len(df)
        self.logger.info(f"Cleaning report: {report.as_dict()}")
        return df[["basket_id", "member_id", "date", "item", "quantity"]], report

    @staticmethod
    def normalise_item(name: object) -> str:
        """'  Whole  Milk ' -> 'whole milk'. Lower-casing makes matching case-insensitive."""
        if not isinstance(name, str):
            return ""
        return _WHITESPACE.sub(" ", name).strip().lower()

    @staticmethod
    def to_baskets(clean: pd.DataFrame) -> dict[str, set[str]]:
        """Group items bought by the same member on the same date into one basket [R16]."""
        return {bid: set(items) for bid, items in clean.groupby("basket_id")["item"]}

    # ---- individual steps -------------------------------------------------
    def _reject(self, rows: pd.DataFrame, reason: str) -> None:
        if rows.empty:
            return
        out = pd.DataFrame({
            "line_no": rows["line_no"].astype(int),
            "member_raw": rows["Member_number"].astype("string").fillna(""),
            "date_raw": rows["Date"].astype("string").fillna(""),
            "item_raw": rows["itemDescription"].astype("string").fillna(""),
            "reason": reason,
        })
        self._rejects.append(out[REJECTED_COLUMNS])

    def _drop_missing(self, df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
        for col in ("Member_number", "Date", "itemDescription"):
            df[col] = df[col].astype("string").str.strip().replace("", pd.NA)
        missing = df[["Member_number", "Date", "itemDescription"]].isna().any(axis=1)
        self._reject(df[missing], "missing value")
        report.missing_dropped = int(missing.sum())
        return df[~missing]

    def _clean_members(self, df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
        member = pd.to_numeric(df["Member_number"], errors="coerce")
        valid = member.notna() & (member > 0) & (member == member.round())
        report.invalid_member_dropped = int((~valid).sum())
        self._reject(df[~valid], "member number is not a positive whole number")
        df = df[valid].copy()
        df["member_id"] = member[valid].astype("int64")
        return df

    def _parse_dates(self, df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
        parsed = pd.to_datetime(df["Date"], format=self.date_format, errors="coerce")
        # Fallback for rows written in a different but still day-first format
        # (e.g. '21/07/2015'). Ambiguous dates are read day-first, matching the file.
        missing = parsed.isna()
        if missing.any():
            parsed.loc[missing] = pd.to_datetime(df.loc[missing, "Date"], dayfirst=True,
                                                 errors="coerce", format="mixed")
        valid = parsed.notna()
        report.invalid_date_dropped = int((~valid).sum())
        self._reject(df[~valid], "date could not be read")
        df = df[valid].copy()
        df["date"] = parsed[valid].dt.normalize()
        return df

    def _resolve_duplicates(self, df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
        keys = ["member_id", "date", "item"]
        report.exact_duplicate_rows = int(df.duplicated(subset=keys).sum())
        grouped = df.groupby(keys, as_index=False).size().rename(columns={"size": "quantity"})
        if self.duplicate_policy == "drop":
            grouped["quantity"] = 1
        return grouped
