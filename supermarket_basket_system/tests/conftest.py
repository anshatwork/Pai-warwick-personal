"""Shared pytest fixtures [R34]. Tests run against tiny hand-made data whose
correct answers can be worked out by hand, plus an in-memory SQLite DB."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from api.auth import get_mailer  # noqa: E402
from api.dependencies import get_config  # noqa: E402
from api.main import create_app  # noqa: E402
from basket_system.app import BasketApplication  # noqa: E402
from basket_system.auth import AuthService  # noqa: E402
from basket_system.config import AppConfig  # noqa: E402
from basket_system.database import DatabaseManager  # noqa: E402
from basket_system.mailer import ConsoleMailer  # noqa: E402
from basket_system.repository import UserRepository  # noqa: E402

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
                    log_file=tmp_path / "log.txt", min_pair_support=1, min_itemset_support=2,
                    related_min_weight=1)
    application = BasketApplication(cfg, db_path=":memory:")
    application.import_csv()
    yield application
    application.close()


# ---- API helpers (shared by the test_api*.py files) ----------------------
def make_config(tmp_path, csv=None) -> AppConfig:
    return AppConfig(raw_csv=csv or tmp_path / "none.csv", database=tmp_path / "api.db",
                     schema=ROOT / "sql" / "schema.sql", export_dir=tmp_path / "exports",
                     chart_dir=tmp_path / "charts", log_file=tmp_path / "log.txt")


def sign_in_as(config: AppConfig, email: str, role: str) -> str:
    """Create an account (if needed) straight in the database and return a
    session token, skipping the emailed code. Used to test as each role."""
    db = DatabaseManager(config.database, config.schema)
    try:
        db.create_schema()
        auth = AuthService(UserRepository(db), ConsoleMailer())
        if auth.users.find_user_by_email(email) is None:
            auth.add_user(email, role)
        return auth.issue_session(email).token
    finally:
        db.close()


def client_for(config: AppConfig, role: str | None = "manager", mailer: ConsoleMailer | None = None) -> TestClient:
    """API client signed in as ``role`` (None: not signed in)."""
    app = create_app()
    app.dependency_overrides[get_config] = lambda: config
    outbox = mailer or ConsoleMailer()
    app.dependency_overrides[get_mailer] = lambda: outbox
    client = TestClient(app)
    client.outbox = outbox  # tests read sent codes here
    if role:
        client.headers["Authorization"] = f"Bearer {sign_in_as(config, f'{role}@test.example', role)}"
    return client


@pytest.fixture
def client(tmp_path, raw_df) -> TestClient:
    """API backed by a file database loaded with the tiny test dataset."""
    csv = tmp_path / "tiny.csv"
    raw_df.to_csv(csv, index=False)
    config = make_config(tmp_path, csv)
    loader = BasketApplication(config)
    loader.import_csv()
    loader.close()
    return client_for(config)
