"""Load the raw basket CSV and validate its structure.

Reading with ``dtype=str`` keeps every value exactly as written so that the
cleaner, not pandas, decides how to interpret it [R15][R16].
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .activity_logger import ActivityLogger

REQUIRED_COLUMNS: tuple[str, ...] = ("Member_number", "Date", "itemDescription")


class DataValidationError(ValueError):
    """Raised when the input file does not have the expected structure."""


class DataLoader:
    def __init__(self, csv_path: Path, logger: ActivityLogger | None = None) -> None:
        self.csv_path = Path(csv_path)
        self.logger = logger or ActivityLogger()

    def load(self) -> pd.DataFrame:
        if not self.csv_path.exists():
            raise FileNotFoundError(
                f"Dataset not found at {self.csv_path}. Download it (see README) "
                "or point config.ini [paths] raw_csv at it."
            )
        df = pd.read_csv(self.csv_path, dtype=str, keep_default_na=True)
        df.columns = [c.strip() for c in df.columns]
        self.validate_columns(df)
        self.logger.info(f"Loaded {len(df):,} raw rows from {self.csv_path.name}")
        return df[list(REQUIRED_COLUMNS)]

    @staticmethod
    def validate_columns(df: pd.DataFrame) -> None:
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise DataValidationError(f"Missing required column(s): {', '.join(missing)}")
