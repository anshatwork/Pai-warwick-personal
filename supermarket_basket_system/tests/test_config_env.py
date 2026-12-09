"""BASKET_CONFIG and BASKET_DATABASE apply to the CLI and the API alike."""

from __future__ import annotations

import pytest

from api.dependencies import get_config
from basket_system import cli
from basket_system.config import PROJECT_ROOT, AppConfig


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("BASKET_CONFIG", "BASKET_DATABASE"):
        monkeypatch.delenv(name, raising=False)
    get_config.cache_clear()
    yield
    get_config.cache_clear()


def test_defaults_come_from_config_ini():
    assert AppConfig.load() == AppConfig.from_file(PROJECT_ROOT / "config.ini")


def test_database_override_leaves_other_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("BASKET_DATABASE", str(tmp_path / "other.db"))
    config = AppConfig.load()
    assert config.database == (tmp_path / "other.db").resolve()
    assert config.schema == PROJECT_ROOT / "sql" / "schema.sql"


def test_alternative_config_file_and_explicit_path_wins(monkeypatch, tmp_path):
    ini = tmp_path / "other.ini"
    ini.write_text((PROJECT_ROOT / "config.ini").read_text().replace("top_k = 10", "top_k = 7"))
    monkeypatch.setenv("BASKET_CONFIG", str(ini))
    assert AppConfig.load().top_k == 7
    assert AppConfig.load(PROJECT_ROOT / "config.ini").top_k == 10  # --config beats the variable
    monkeypatch.setenv("BASKET_CONFIG", str(tmp_path / "missing.ini"))
    with pytest.raises(FileNotFoundError):
        AppConfig.load()


def test_api_uses_the_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("BASKET_DATABASE", str(tmp_path / "api.db"))
    assert get_config().database == (tmp_path / "api.db").resolve()


def test_cli_uses_the_overrides(monkeypatch, tmp_path):
    """The CLI writes to the database named in BASKET_DATABASE, not to output/basket.db."""
    db = tmp_path / "cli.db"
    monkeypatch.setenv("BASKET_DATABASE", str(db))
    out: list[str] = []
    err: list[str] = []
    assert cli.main(["summary"], out=out.append, err=err.append) == 1  # new, empty database
    assert "import" in err[0]
    assert db.exists()
