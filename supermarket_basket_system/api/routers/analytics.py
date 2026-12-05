"""Read-only analytics endpoints. Routes only translate HTTP to service calls;
SQL stays in the repository."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from basket_system.analytics import BasketAnalytics
from basket_system.repository import BasketRepository

from ..dependencies import get_analytics, get_repository
from ..schemas import BasketSizeCount, ItemFrequency, MemberActivity, PeriodCount, RepeatRate, Summary

router = APIRouter(tags=["analytics"])


@router.get("/summary", response_model=Summary)
def summary(analytics: BasketAnalytics = Depends(get_analytics)) -> Summary:
    overview = analytics.overview()
    return Summary(**dict(zip(overview["metric"], overview["value"], strict=True)))


@router.get("/items", response_model=list[ItemFrequency])
def item_frequencies(
    limit: int = Query(10, ge=1, le=500),
    order: Literal["most", "least"] = "most",
    analytics: BasketAnalytics = Depends(get_analytics),
) -> list[dict]:
    df = (analytics.most_frequent_items(limit) if order == "most"
          else analytics.least_frequent_items(limit))
    return df.to_dict(orient="records")


@router.get("/members/top", response_model=list[MemberActivity])
def most_active_members(
    limit: int = Query(10, ge=1, le=500),
    analytics: BasketAnalytics = Depends(get_analytics),
) -> list[dict]:
    return analytics.most_active_members(limit).to_dict(orient="records")


@router.get("/activity", response_model=list[PeriodCount])
def activity(
    period: Literal["day", "month", "year"] = "month",
    analytics: BasketAnalytics = Depends(get_analytics),
) -> list[dict]:
    """Baskets per day, month or year, oldest first (for a line chart)."""
    return analytics.activity(period).to_dict(orient="records")


@router.get("/basket-sizes", response_model=list[BasketSizeCount])
def basket_sizes(analytics: BasketAnalytics = Depends(get_analytics)) -> list[dict]:
    """How many baskets contain 1, 2, 3, ... distinct items (for a histogram)."""
    return analytics.basket_size_distribution().to_dict(orient="records")


@router.get("/items/search", response_model=list[str])
def search_items(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(10, ge=1, le=50),
    repo: BasketRepository = Depends(get_repository),
) -> list[str]:
    """Item names for a search box: names starting with `q` first, then names containing it."""
    return repo.search_item_names(q, limit)


@router.get("/items/repeat-rate", response_model=list[RepeatRate])
def repeat_purchase_rate(
    limit: int = Query(10, ge=1, le=500),
    min_buyers: int = Query(5, ge=1, description="ignore items bought by fewer members"),
    analytics: BasketAnalytics = Depends(get_analytics),
) -> list[dict]:
    """Share of an item's buyers who bought it again on a different date."""
    return analytics.repeat_purchase_rate(limit, min_buyers).to_dict(orient="records")
