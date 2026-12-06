"""FastAPI application factory.

Run locally:
    uvicorn api.main:app --reload
Interactive docs are served at http://127.0.0.1:8000/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from basket_system import __version__

from .routers import admin, algorithms, analytics, charts, edits, exports, health, records

# Origins of local frontend dev servers allowed to call the API (Vite, CRA).
DEFAULT_ORIGINS = ["http://localhost:5173", "http://localhost:3000"]


def create_app(allowed_origins: list[str] | None = None) -> FastAPI:
    app = FastAPI(title="Supermarket Basket Analytics API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins or DEFAULT_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix="/api")
    app.include_router(analytics.router, prefix="/api")
    app.include_router(records.router, prefix="/api")
    app.include_router(algorithms.router, prefix="/api")
    app.include_router(edits.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    app.include_router(exports.router, prefix="/api")
    app.include_router(charts.router, prefix="/api")
    return app


app = create_app()
