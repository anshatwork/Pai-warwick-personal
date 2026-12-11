"""Deals: suggestions and publishing (manager), the live list (staff), and a
customer's own page (/me). See basket_system/deals.py for the scoring."""

from collections.abc import Iterator
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status

from basket_system.algorithm_service import AlgorithmService
from basket_system.data_cleaner import DataCleaner
from basket_system.deals import DealEngine
from basket_system.repository import BasketRepository, DealRepository

from ..auth import Auditor, as_manager, as_staff, current_user, manager_auditor
from ..dependencies import get_algorithms, get_repository
from ..schemas import (
    BasketLine,
    Deal,
    DealKind,
    DealStatus,
    DealSuggestion,
    DealUpdate,
    MemberDeal,
    MemberProfile,
    NewDeal,
)
from .edits import http_errors

router = APIRouter(tags=["deals"])


def get_deals(repo: BasketRepository = Depends(get_repository)) -> Iterator[DealRepository]:
    yield DealRepository(repo.db)  # same connection as the request's repository


def get_engine(repo: BasketRepository = Depends(get_repository),
               algorithms: AlgorithmService = Depends(get_algorithms)) -> DealEngine:
    return DealEngine(algorithms.graph, repo)


@router.get("/deals/suggestions", response_model=list[DealSuggestion], dependencies=[Depends(as_manager)])
def suggestions(kind: DealKind = "bundle", k: int = Query(10, ge=1, le=50),
                engine: DealEngine = Depends(get_engine)) -> list[dict]:
    return engine.suggestions(kind, k)


@router.get("/deals", response_model=list[Deal], dependencies=[Depends(as_staff)])
def list_deals(status_: DealStatus | None = Query("active", alias="status"),
               deals: DealRepository = Depends(get_deals)) -> list[dict]:
    return deals.list_deals(status_)


@router.post("/deals", response_model=Deal, status_code=status.HTTP_201_CREATED)
def publish(body: NewDeal, deals: DealRepository = Depends(get_deals),
            repo: BasketRepository = Depends(get_repository), who: Auditor = Depends(manager_auditor)) -> dict:
    deal = body.model_dump()
    deal["target_item"] = DataCleaner.normalise_item(deal["target_item"])
    deal["trigger_item"] = DataCleaner.normalise_item(deal["trigger_item"]) or None
    known = set(repo.item_names())
    for name in (deal["target_item"], deal["trigger_item"]):
        if name is not None and name not in known:
            raise HTTPException(404, f"Unknown item '{name}'")
    if deal["kind"] != "winback" and deal["trigger_item"] is None:
        raise HTTPException(422, "A bundle or slow-mover deal needs a trigger item")
    deal["title"] = deal["title"] or (f"Buy {deal['trigger_item']}, get {deal['discount_pct']}% off "
                                      f"{deal['target_item']}" if deal["trigger_item"]
                                      else f"{deal['discount_pct']}% off {deal['target_item']}")
    with http_errors():
        deal_id = deals.create_deal(deal, who.user["user_id"], datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S"))
        who.log("PUBLISH_DEAL", f"deal={deal_id} {deal['title']!r}")
        return deals.get_deal(deal_id)


@router.patch("/deals/{deal_id}", response_model=Deal)
def update(deal_id: int, body: DealUpdate, deals: DealRepository = Depends(get_deals),
           who: Auditor = Depends(manager_auditor)) -> dict:
    with http_errors():
        deals.update_deal(deal_id, body.status, body.discount_pct)
        who.log("UPDATE_DEAL", f"deal={deal_id} {body.model_dump(exclude_none=True)}")
        return deals.get_deal(deal_id)


# ---- a customer's own data -------------------------------------------------------
def member_of(user: dict = Depends(current_user)) -> int:
    if user["member_id"] is None:
        raise HTTPException(404, "This account is not linked to a member number")
    return int(user["member_id"])


@router.get("/me/deals", response_model=list[MemberDeal])
def my_deals(k: int = Query(5, ge=1, le=20), member_id: int = Depends(member_of),
             deals: DealRepository = Depends(get_deals), engine: DealEngine = Depends(get_engine)) -> list[dict]:
    return engine.for_member(member_id, deals.list_deals("active"), k)


@router.get("/me/profile", response_model=MemberProfile)
def my_profile(member_id: int = Depends(member_of), repo: BasketRepository = Depends(get_repository)) -> dict:
    n, counts = repo.member_item_counts(member_id)
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {"member_id": member_id, "baskets": n,
            "favourites": [{"item_name": i, "baskets_containing": c, "units": c} for i, c in top]}


@router.get("/me/baskets", response_model=list[BasketLine])
def my_baskets(limit: int = Query(200, ge=1, le=1000), member_id: int = Depends(member_of),
               repo: BasketRepository = Depends(get_repository)) -> list[dict]:
    """The member's own basket lines, newest first."""
    lines = repo.filter_lines(member_id=member_id, limit=None)
    return lines.sort_values(["purchase_date", "item_name"], ascending=[False, True]).head(limit) \
        .to_dict(orient="records")
