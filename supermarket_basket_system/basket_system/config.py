"""Application configuration loaded from an INI file.

Uses the standard-library ``configparser`` [R13] and a frozen ``dataclass``
[R6] so settings cannot be changed by accident after start-up.

Two environment variables override the file, for both the CLI and the API, so
the same code can run against another database without editing config.ini:

    BASKET_CONFIG    path to an alternative config.ini
    BASKET_DATABASE  path of the SQLite file (overrides [paths] database)
"""

from __future__ import annotations

import configparser
import os
from dataclasses import dataclass, replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class AppConfig:
    raw_csv: Path
    database: Path
    schema: Path
    export_dir: Path
    chart_dir: Path
    log_file: Path
    date_format: str = "%d-%m-%Y"
    duplicate_policy: str = "aggregate"
    top_k: int = 10
    min_pair_support: int = 3
    min_itemset_support: int = 3
    max_itemset_size: int = 3
    graph_chart_edges: int = 25
    related_min_weight: int = 10

    @classmethod
    def from_file(cls, path: str | Path = PROJECT_ROOT / "config.ini") -> AppConfig:
        parser = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
        if not parser.read(path):
            raise FileNotFoundError(f"Configuration file not found: {path}")

        def p(key: str) -> Path:
            value = Path(parser.get("paths", key))
            return value if value.is_absolute() else PROJECT_ROOT / value

        policy = parser.get("cleaning", "duplicate_policy", fallback="aggregate").strip().lower()
        if policy not in {"aggregate", "drop"}:
            raise ValueError("duplicate_policy must be 'aggregate' or 'drop'")

        return cls(
            raw_csv=p("raw_csv"),
            database=p("database"),
            schema=p("schema"),
            export_dir=p("export_dir"),
            chart_dir=p("chart_dir"),
            log_file=p("log_file"),
            date_format=parser.get("cleaning", "date_format", fallback="%d-%m-%Y", raw=True),
            duplicate_policy=policy,
            top_k=parser.getint("algorithms", "top_k", fallback=10),
            min_pair_support=parser.getint("algorithms", "min_pair_support", fallback=3),
            min_itemset_support=parser.getint("algorithms", "min_itemset_support", fallback=3),
            max_itemset_size=parser.getint("algorithms", "max_itemset_size", fallback=3),
            graph_chart_edges=parser.getint("algorithms", "graph_chart_edges", fallback=25),
            related_min_weight=parser.getint("algorithms", "related_min_weight", fallback=10),
        )

    @classmethod
    def load(cls, path: str | Path | None = None) -> AppConfig:
        """Settings for a run: ``path`` if given, else $BASKET_CONFIG, else the
        project's config.ini; then $BASKET_DATABASE, if set, replaces the database."""
        config = cls.from_file(path or os.environ.get("BASKET_CONFIG") or PROJECT_ROOT / "config.ini")
        database = os.environ.get("BASKET_DATABASE")
        if database:
            config = replace(config, database=Path(database).expanduser().resolve())
        return config

    def ensure_output_dirs(self) -> None:
        for folder in (self.database.parent, self.export_dir, self.chart_dir, self.log_file.parent):
            folder.mkdir(parents=True, exist_ok=True)
