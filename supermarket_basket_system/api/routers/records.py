"""Search basket records with filters and paging, and fetch one basket."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from basket_system.repository import BasketRepository, RecordNotFoundError

from ..dependencies import get_repository
from ..schemas import BasketLine, RecordPage

router = APIRouter(tags=["records"])


@router.get("/records", response_model=RecordPage)
def search_records(
    member_id: int | None = Query(None, ge=1),
    item: str | None = Query(None, min_length=1, max_length=100, description="part of an item name"),
    start: date | None = Query(None, description="from date, YYYY-MM-DD"),
    end: date | None = Query(None, description="to date, YYYY-MM-DD"),
    min_size: int | None = Query(None, ge=1),
    max_size: int | None = Query(None, ge=1),
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=1900, le=2100),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    repo: BasketRepository = Depends(get_repository),
) -> RecordPage:
    if start and end and start > end:
        raise HTTPException(422, "start must be on or before end")
    if min_size and max_size and min_size > max_size:
        raise HTTPException(422, "min_size must not exceed max_size")
    filters = dict(member_id=member_id, item=item, start=start, end=end,
                   min_size=min_size, max_size=max_size, month=month, year=year)
    rows = repo.filter_lines(**filters, limit=limit, offset=offset)
    return RecordPage(total=repo.count_lines(**filters), limit=limit, offset=offset,
                      items=rows.to_dict(orient="records"))


@router.get("/baskets/{transaction_id}", response_model=list[BasketLine])
def get_basket(transaction_id: int, repo: BasketRepository = Depends(get_repository)) -> list[dict]:
    try:
        return repo.get_basket(transaction_id).to_dict(orient="records")
    except RecordNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
