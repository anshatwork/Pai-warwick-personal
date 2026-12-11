"""Store-layout insights for managers: pairs to shelve together, zones of
related items and anchor items. See basket_system/placement.py."""

from fastapi import APIRouter, Depends, Query

from basket_system.algorithm_service import AlgorithmService
from basket_system.placement import LayoutAdvisor

from ..auth import as_manager
from ..dependencies import get_algorithms
from ..schemas import LayoutReport

router = APIRouter(tags=["layout"], dependencies=[Depends(as_manager)])


@router.get("/insights/layout", response_model=LayoutReport)
def layout(min_co_baskets: int = Query(20, ge=1, description="fewest shared baskets for a pair to count"),
           min_lift: float = Query(1.1, ge=0.5, le=10),
           max_zone_size: int = Query(6, ge=2, le=30, description="most items in one zone (one bay or aisle end)"),
           k: int = Query(15, ge=1, le=100, description="pairs to list"),
           algorithms: AlgorithmService = Depends(get_algorithms)) -> dict:
    return LayoutAdvisor(algorithms.graph).report(min_co_baskets, min_lift, max_zone_size, k)
