"""Read-only analytics endpoints. Routes only translate HTTP to service calls;
SQL stays in the repository."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from basket_system.analytics import BasketAnalytics

from ..dependencies import get_analytics
from ..schemas import ItemFrequency, Summary

router = APIRouter(tags=["analytics"])


@router.get("/summary", response_model=Summary)
def summary(analytics: BasketAnalytics = Depends(get_analytics)) -> Summary:
    overview = analytics.overview()
    return Summary(**dict(zip(overview["metric"], overview["value"])))


@router.get("/items", response_model=list[ItemFrequency])
def item_frequencies(
    limit: int = Query(10, ge=1, le=500),
    order: Literal["most", "least"] = "most",
    analytics: BasketAnalytics = Depends(get_analytics),
) -> list[dict]:
    df = (analytics.most_frequent_items(limit) if order == "most"
          else analytics.least_frequent_items(limit))
    return df.to_dict(orient="records")
