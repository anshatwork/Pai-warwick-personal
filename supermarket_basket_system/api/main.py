"""FastAPI application factory.

Run locally:
    uvicorn api.main:app --reload
Interactive docs are served at http://127.0.0.1:8000/docs
"""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from basket_system import __version__

from . import errors
from .auth import as_staff
from .routers import (
    admin,
    algorithms,
    analytics,
    auth,
    charts,
    data_fixes,
    deals,
    edits,
    exports,
    health,
    layout,
    records,
    users,
)
from .settings import cors_origins


def create_app(allowed_origins: list[str] | None = None) -> FastAPI:
    app = FastAPI(title="Supermarket Basket Analytics API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins or cors_origins(),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    errors.install(app)
    # Who may call what (docs/ROLES_LOGIN_DEALS.md). Health and sign-in are open;
    # the shop-wide dashboards are for staff and managers; edits and admin
    # check their own roles route by route.
    staff = [Depends(as_staff)]
    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    app.include_router(analytics.router, prefix="/api", dependencies=staff)
    app.include_router(records.router, prefix="/api", dependencies=staff)
    app.include_router(algorithms.router, prefix="/api", dependencies=staff)
    app.include_router(exports.router, prefix="/api", dependencies=staff)
    app.include_router(charts.router, prefix="/api", dependencies=staff)
    app.include_router(data_fixes.router, prefix="/api")  # before edits: /items/merge vs PATCH /items/{item:path}
    app.include_router(edits.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    app.include_router(deals.router, prefix="/api")  # roles checked per route; /me is for any signed-in member
    app.include_router(layout.router, prefix="/api")  # managers
    return app


app = create_app()
