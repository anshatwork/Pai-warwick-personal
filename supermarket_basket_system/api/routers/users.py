"""Account management and the audit log (manager only).

A manager adds staff by email; the new person then signs in with a code sent
to that address (or Google), so the manager never handles a password.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from basket_system.auth import AuthService
from basket_system.repository import RecordConflictError, RecordNotFoundError

from ..auth import as_manager, get_auth
from ..schemas import AuditEntry, NewUser, Role, User, UserUpdate

router = APIRouter(tags=["users"], dependencies=[Depends(as_manager)])


@router.get("/users", response_model=list[User])
def list_users(role: Role | None = None, auth: AuthService = Depends(get_auth)) -> list[dict]:
    return auth.users.list_users(role)


@router.post("/users", response_model=User, status_code=status.HTTP_201_CREATED)
def add_user(body: NewUser, auth: AuthService = Depends(get_auth),
             manager: dict = Depends(as_manager)) -> dict:
    try:
        return auth.add_user(body.email, body.role, by=manager["user_id"], member_id=body.member_id,
                             display_name=body.display_name)
    except RecordConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.patch("/users/{user_id}", response_model=User)
def update_user(user_id: int, body: UserUpdate, auth: AuthService = Depends(get_auth),
                manager: dict = Depends(as_manager)) -> dict:
    try:
        return auth.update_user(user_id, manager["user_id"], **body.model_dump(exclude_unset=True))
    except RecordNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RecordConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/audit", response_model=list[AuditEntry])
def audit(limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0),
          auth: AuthService = Depends(get_auth)) -> list[dict]:
    return auth.users.audit_entries(limit, offset)
