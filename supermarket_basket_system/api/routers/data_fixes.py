"""Manager tools for malformed data: rows the importer rejected, and item
names that look like duplicates. Every change is audited."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status

from basket_system.data_cleaner import DataCleaner
from basket_system.data_fixes import DataFixService
from basket_system.repository import BasketRepository

from ..auth import Auditor, as_manager, manager_auditor
from ..dependencies import get_repository
from ..schemas import BasketLine, ItemMerge, MergeResult, RejectedFix, RejectedSummary, SimilarItems
from .edits import _basket, http_errors

router = APIRouter(tags=["data fixes"], dependencies=[Depends(as_manager)])


@router.get("/data-issues", response_model=RejectedSummary)
def rejected(status_: Literal["open", "fixed", "discarded"] | None = Query("open", alias="status"),
             limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0),
             repo: BasketRepository = Depends(get_repository)) -> dict:
    return {"counts": repo.rejected_counts(), "rows": repo.rejected_rows(status_, limit, offset)}


@router.post("/data-issues/{row_id}/fix", response_model=list[BasketLine])
def fix(row_id: int, body: RejectedFix, repo: BasketRepository = Depends(get_repository),
        who: Auditor = Depends(manager_auditor)) -> list[dict]:
    with http_errors():
        tx = DataFixService(repo).fix_rejected(row_id, body.member_id, body.purchase_date.isoformat(), body.item,
                                               body.quantity, by=who.user["user_id"])
        who.log("FIX_REJECTED_ROW", f"row={row_id} -> tx={tx}")
        return _basket(repo, tx)


@router.post("/data-issues/{row_id}/discard", status_code=status.HTTP_204_NO_CONTENT)
def discard(row_id: int, repo: BasketRepository = Depends(get_repository),
            who: Auditor = Depends(manager_auditor)) -> Response:
    with http_errors():
        repo.get_rejected(row_id)
        DataFixService(repo).discard_rejected(row_id, by=who.user["user_id"])
        who.log("DISCARD_REJECTED_ROW", f"row={row_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/data-issues/items", response_model=list[SimilarItems])
def similar_items(min_similarity: float = Query(0.85, ge=0.5, le=1.0), limit: int = Query(50, ge=1, le=500),
                  repo: BasketRepository = Depends(get_repository)) -> list[dict]:
    return DataFixService(repo).similar_items(min_similarity, limit)


@router.post("/items/merge", response_model=MergeResult)
def merge(body: ItemMerge, repo: BasketRepository = Depends(get_repository),
          who: Auditor = Depends(manager_auditor)) -> dict:
    with http_errors():
        moved = repo.merge_items(body.source, body.target)
        who.log("MERGE_ITEMS", f"{body.source!r} -> {body.target!r} lines={moved}")
    return {"source": DataCleaner.normalise_item(body.source), "target": DataCleaner.normalise_item(body.target),
            "lines_moved": moved}
