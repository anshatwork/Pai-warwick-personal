"""Who is calling, and may they? Route dependencies for authentication.

    user: dict = Depends(current_user)          any signed-in user
    Depends(require_role("staff"))              staff or manager
    Depends(require_role("manager"))            manager only

The token comes from ``Authorization: Bearer <token>``. A missing, expired or
revoked token is 401 (sign in again); a valid token with too low a role is 403.
Checks run on the server for every request: hiding a button in the frontend is
not access control.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from functools import lru_cache

from fastapi import Depends, HTTPException, Request

from basket_system.activity_logger import ActivityLogger
from basket_system.auth import AuthService, has_role
from basket_system.config import AppConfig
from basket_system.database import DatabaseManager
from basket_system.mailer import Mailer, mailer_from_env
from basket_system.repository import UserRepository

from .dependencies import get_config
from .settings import manager_emails, session_days


@lru_cache
def get_mailer() -> Mailer:
    """One mailer per process. Tests replace it to read the codes sent."""
    return mailer_from_env()


def get_auth(config: AppConfig = Depends(get_config), mailer: Mailer = Depends(get_mailer)) -> Iterator[AuthService]:
    db = DatabaseManager(config.database, config.schema, ActivityLogger(config.log_file), check_same_thread=False)
    try:
        db.create_schema()
        yield AuthService(UserRepository(db), mailer, session_days(), manager_emails())
    finally:
        db.close()


def bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def current_user(request: Request, auth: AuthService = Depends(get_auth)) -> dict:
    user = auth.user_for_token(bearer_token(request))
    if user is None:
        raise HTTPException(401, "Sign in to continue", headers={"WWW-Authenticate": "Bearer"})
    request.state.user = user
    return user


def require_role(role: str) -> Callable[[dict], dict]:
    def check(user: dict = Depends(current_user)) -> dict:
        if not has_role(user["role"], role):
            raise HTTPException(403, f"This needs a {role} account")
        return user
    return check


class Auditor:
    """The signed-in user plus a way to record what they changed."""

    def __init__(self, user: dict, auth: AuthService) -> None:
        self.user, self.auth = user, auth

    def log(self, action: str, detail: str = "") -> None:
        self.auth.audit(self.user["user_id"], action, detail)


def audited(role: str) -> Callable[..., Auditor]:
    """Dependency for write routes: checks the role, returns an Auditor."""
    checker = require_role(role)

    def build(user: dict = Depends(checker), auth: AuthService = Depends(get_auth)) -> Auditor:
        return Auditor(user, auth)
    return build


# Named once so routes can write Depends(as_manager) (ruff B008 forbids calls in defaults).
as_staff = require_role("staff")
as_manager = require_role("manager")
staff_auditor = audited("staff")
manager_auditor = audited("manager")
