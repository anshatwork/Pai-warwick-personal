"""Shared pytest fixtures [R34]. Tests run against tiny hand-made data whose
correct answers can be worked out by hand, plus an in-memory SQLite DB."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from basket_system.app import BasketApplication  # noqa: E402
from basket_system.config import AppConfig  # noqa: E402

# 4 baskets: bread+butter appear together in 3 of them.
RAW_ROWS = [
    ("1", "01-01-2015", "bread"), ("1", "01-01-2015", "butter"), ("1", "01-01-2015", "milk"),
    ("2", "01-01-2015", "bread"), ("2", "01-01-2015", "butter"),
    ("1", "02-01-2015", "Bread "), ("1", "02-01-2015", "butter"), ("1", "02-01-2015", "jam"),
    ("3", "15-02-2015", "milk"), ("3", "15-02-2015", "milk"),          # duplicate row
    ("", "01-01-2015", "eggs"), ("4", "99-99-2015", "eggs"),           # missing member, bad date
]


@pytest.fixture
def raw_df() -> pd.DataFrame:
    return pd.DataFrame(RAW_ROWS, columns=["Member_number", "Date", "itemDescription"])


@pytest.fixture
def app(tmp_path, raw_df) -> BasketApplication:
    csv = tmp_path / "tiny.csv"
    raw_df.to_csv(csv, index=False)
    cfg = AppConfig(raw_csv=csv, database=tmp_path / "t.db", schema=ROOT / "sql" / "schema.sql",
                    export_dir=tmp_path / "exports", chart_dir=tmp_path / "charts",
                    log_file=tmp_path / "log.txt", min_pair_support=1, min_itemset_support=2)
    application = BasketApplication(cfg, db_path=":memory:")
    application.import_csv()
    yield application
    application.close()
