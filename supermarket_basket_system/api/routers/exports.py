"""Download results as CSV or Excel. Files are built in memory and streamed
back, so nothing is written to the server's disk."""

import io
from collections.abc import Callable
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from basket_system.algorithm_service import AlgorithmService
from basket_system.analytics import BasketAnalytics
from basket_system.app import BasketApplication
from basket_system.config import AppConfig

from ..dependencies import get_algorithms, get_analytics, get_config

router = APIRouter(prefix="/export", tags=["export"])

Dataset = Literal["items", "least_items", "members", "activity", "basket_sizes",
                  "top_pairs", "itemsets", "hubs", "repeat_rate"]

CSV_TYPE = "text/csv; charset=utf-8"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _download(content: bytes, media_type: str, filename: str) -> Response:
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/csv")
def export_csv(
    dataset: Dataset,
    limit: int = Query(100, ge=1, le=5000, description="rows for ranked datasets"),
    analytics: BasketAnalytics = Depends(get_analytics),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> Response:
    """One table as a CSV file. Ranked tables are cut to `limit` rows."""
    builders: dict[str, Callable[[], pd.DataFrame]] = {
        "items": lambda: analytics.most_frequent_items(limit),
        "least_items": lambda: analytics.least_frequent_items(limit),
        "members": lambda: analytics.most_active_members(limit),
        "activity": lambda: analytics.activity("month"),
        "basket_sizes": analytics.basket_size_distribution,
        "top_pairs": lambda: algorithms.top_pairs(limit),
        "itemsets": lambda: algorithms.frequent_itemsets(top=limit),
        "hubs": lambda: algorithms.hub_items(limit),
        "repeat_rate": lambda: analytics.repeat_purchase_rate(limit),
    }
    frame = builders[dataset]()
    return _download(frame.to_csv(index=False).encode(), CSV_TYPE, f"{dataset}.csv")


@router.get("/report.xlsx")
def export_report(config: AppConfig = Depends(get_config)) -> Response:
    """The full report as one Excel workbook, one sheet per table."""
    application = BasketApplication(config)
    try:
        if not application.has_data():
            raise HTTPException(409, "The database is empty. Import the CSV first (POST /api/import).")
        sheets = application.full_report()
    finally:
        application.close()
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name[:31], index=False)
    return _download(buffer.getvalue(), XLSX_TYPE, "basket_report.xlsx")
