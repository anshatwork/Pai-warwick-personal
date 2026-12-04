"""Liveness check so a frontend or deployment can confirm the API is up."""

from fastapi import APIRouter

from basket_system import __version__

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
