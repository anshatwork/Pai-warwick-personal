"""Create, update and delete basket data. Each route calls one repository
method and maps its exceptions to HTTP status codes:

    RecordNotFoundError  -> 404  (no such basket / item)
    RecordConflictError  -> 409  (edit would duplicate a unique row)
    ValueError           -> 422  (bad value, e.g. blank name)

Edits are lost if the CSV is imported again, because import rebuilds the tables.


Unlike the CLI, the API does not update the cached graph in place: the one
graph object is shared by request threads, and changing its dicts while
another request iterates them could fail ("dictionary changed size during
iteration") or return half-updated counts. Each write clears the cache and the
next read rebuilds it, which is safe without locking every read.


"""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, Response, status

from basket_system.data_cleaner import DataCleaner
from basket_system.repository import BasketRepository, RecordConflictError, RecordNotFoundError

from ..auth import Auditor, manager_auditor, staff_auditor
from ..dependencies import get_repository
from ..graph_cache import graph_cache
from ..schemas import BasketLine, DateUpdate, ItemRename, NewBasketItem, QuantityUpdate

router = APIRouter(tags=["edits"])


@contextmanager
def http_errors() -> Iterator[None]:
    try:
        yield
    except RecordNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RecordConflictError as exc:  # before ValueError: it is a subclass
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        graph_cache.clear()  # the file change counter would also catch this; clearing is immediate


def _basket(repo: BasketRepository, transaction_id: int) -> list[dict]:
    return repo.get_basket(transaction_id).to_dict(orient="records")


@router.post("/baskets/items", response_model=list[BasketLine], status_code=status.HTTP_201_CREATED)
def add_item(body: NewBasketItem, repo: BasketRepository = Depends(get_repository),
             who: Auditor = Depends(staff_auditor)) -> list[dict]:
    """Add an item to a member's basket on a date. Creates the basket if needed;
    adding an item already in it increases its quantity. Returns the basket."""
    with http_errors():
        tx = repo.add_basket_item(body.member_id, body.purchase_date.isoformat(), body.item, body.quantity)
        who.log("ADD_ITEM", f"tx={tx} member={body.member_id} date={body.purchase_date} item={body.item!r} "
                            f"qty={body.quantity}")
        return _basket(repo, tx)


@router.patch("/baskets/{transaction_id}/items/{item:path}", response_model=list[BasketLine])
def set_quantity(transaction_id: int, item: str, body: QuantityUpdate,
                 repo: BasketRepository = Depends(get_repository),
                 who: Auditor = Depends(manager_auditor)) -> list[dict]:
    with http_errors():
        repo.update_quantity(transaction_id, item, body.quantity)
        who.log("SET_QUANTITY", f"tx={transaction_id} item={item!r} qty={body.quantity}")
        return _basket(repo, transaction_id)


@router.delete("/baskets/{transaction_id}/items/{item:path}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item(transaction_id: int, item: str, repo: BasketRepository = Depends(get_repository),
                who: Auditor = Depends(manager_auditor)) -> Response:
    """Removing the last item also removes the basket."""
    with http_errors():
        repo.delete_basket_item(transaction_id, item)
        who.log("REMOVE_ITEM", f"tx={transaction_id} item={item!r}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/baskets/{transaction_id}", response_model=list[BasketLine])
def move_basket(transaction_id: int, body: DateUpdate,
                repo: BasketRepository = Depends(get_repository),
                who: Auditor = Depends(manager_auditor)) -> list[dict]:
    with http_errors():
        repo.move_basket_date(transaction_id, body.purchase_date.isoformat())
        who.log("MOVE_BASKET", f"tx={transaction_id} date={body.purchase_date}")
        return _basket(repo, transaction_id)


@router.delete("/baskets/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_basket(transaction_id: int, repo: BasketRepository = Depends(get_repository),
                  who: Auditor = Depends(manager_auditor)) -> Response:
    with http_errors():
        repo.delete_basket(transaction_id)
        who.log("DELETE_BASKET", f"tx={transaction_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/items/{item:path}")
def rename_item(item: str, body: ItemRename, repo: BasketRepository = Depends(get_repository),
                who: Auditor = Depends(manager_auditor)) -> dict:
    """Fix a product name everywhere at once (it is stored in one row)."""
    with http_errors():
        repo.rename_item(item, body.new_name)
        who.log("RENAME_ITEM", f"{item!r} -> {body.new_name!r}")
    return {"item_name": DataCleaner.normalise_item(body.new_name)}
