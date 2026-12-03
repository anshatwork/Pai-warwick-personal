"""Export DataFrames to CSV or Excel (Excel needs openpyxl) [R16][R32]."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from .activity_logger import ActivityLogger


class ReportExporter:
    def __init__(self, export_dir: Path, logger: ActivityLogger | None = None) -> None:
        self.export_dir = Path(export_dir)
        self.export_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger or ActivityLogger()

    def _path(self, name: str, ext: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name) or "export"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return self.export_dir / f"{safe}_{stamp}.{ext}"

    def to_csv(self, df: pd.DataFrame, name: str) -> Path:
        path = self._path(name, "csv")
        df.to_csv(path, index=False)
        self.logger.action(f"EXPORT csv {path.name} ({len(df)} rows)")
        return path

    def to_excel(self, sheets: dict[str, pd.DataFrame], name: str) -> Path:
        """One workbook, one sheet per DataFrame (sheet names max 31 chars)."""
        path = self._path(name, "xlsx")
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for sheet, df in sheets.items():
                df.to_excel(writer, sheet_name=sheet[:31], index=False)
        self.logger.action(f"EXPORT xlsx {path.name} ({len(sheets)} sheets)")
        return path
