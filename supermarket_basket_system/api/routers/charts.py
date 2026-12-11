"""PNG charts drawn by the existing matplotlib service. A frontend can use
them directly (<img src="/api/charts/top-items.png">) or ignore them and draw
its own charts from the JSON endpoints.

matplotlib's pyplot interface keeps global state and is not thread-safe, and
the service saves to a fixed file name, so drawing is serialised with a lock.
"""

from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from basket_system.algorithm_service import AlgorithmService
from basket_system.analytics import BasketAnalytics
from basket_system.config import AppConfig
from basket_system.data_cleaner import DataCleaner
from basket_system.repository import BasketRepository
from basket_system.visualisation import VisualisationService

from ..dependencies import get_algorithms, get_analytics, get_config, get_repository

router = APIRouter(prefix="/charts", tags=["charts"])
_draw_lock = Lock()

ChartName = Literal["top-items", "active-members", "activity", "basket-sizes", "network"]


@router.get("/{name}.png", responses={200: {"content": {"image/png": {}}}, 409: {"description": "No data loaded"}})
def chart(
    name: ChartName,
    limit: int = Query(10, ge=1, le=50, description="bars to show (top-items, active-members)"),
    period: Literal["day", "month", "year"] = "month",
    focus: str | None = Query(None, max_length=100, description="network: only edges touching this item"),
    max_edges: int = Query(25, ge=1, le=100, description="network: edges to draw"),
    by: Literal["excess", "lift", "count"] = Query(
        "excess", description="network: rank edges by shared baskets above chance (default), lift or count"),
    config: AppConfig = Depends(get_config),
    repo: BasketRepository = Depends(get_repository),
    analytics: BasketAnalytics = Depends(get_analytics),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> Response:
    if repo.counts()["baskets"] == 0:
        raise HTTPException(409, "The database is empty. Import the CSV first (POST /api/import).")
    charts = VisualisationService(config.chart_dir)
    with _draw_lock:
        if name == "top-items":
            path = charts.bar_top_items(analytics.most_frequent_items(limit))
        elif name == "active-members":
            path = charts.bar_active_members(analytics.most_active_members(limit))
        elif name == "activity":
            path = charts.line_activity(analytics.activity(period), period)
        elif name == "basket-sizes":
            path = charts.hist_basket_sizes(repo.basket_sizes()["basket_size"])
        else:
            focus_item = DataCleaner.normalise_item(focus) if focus else None
            path = charts.network(algorithms.graph, max_edges, focus_item=focus_item, rank_by=by)
        image = path.read_bytes()
    return Response(image, media_type="image/png")
