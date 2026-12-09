"""Objects injected into route functions with FastAPI's ``Depends``.

Each request gets its own SQLite connection, which is closed when the response
has been sent. Sharing one connection between requests is unsafe because
FastAPI runs ordinary ``def`` routes on a pool of threads.
"""

from collections.abc import Iterator
from functools import lru_cache

from fastapi import Depends

from basket_system.activity_logger import ActivityLogger
from basket_system.algorithm_service import AlgorithmService
from basket_system.analytics import BasketAnalytics
from basket_system.config import AppConfig
from basket_system.database import DatabaseManager
from basket_system.repository import BasketRepository


@lru_cache
def get_config() -> AppConfig:
    """Read the settings once (config.ini plus the BASKET_* environment
    overrides, see config.py). Tests replace this with a temporary database."""
    return AppConfig.load()


def get_repository(config: AppConfig = Depends(get_config)) -> Iterator[BasketRepository]:
    logger = ActivityLogger(config.log_file)
    db = DatabaseManager(config.database, config.schema, logger, check_same_thread=False)
    try:
        # Tables are created only if missing, so an empty database gives zero
        # counts instead of "no such table" errors.
        db.create_schema()
        yield BasketRepository(db, logger)
    finally:
        db.close()


def get_analytics(repo: BasketRepository = Depends(get_repository)) -> BasketAnalytics:
    return BasketAnalytics(repo)


def get_algorithms(repo: BasketRepository = Depends(get_repository)) -> AlgorithmService:
    """The co-occurrence graph is built lazily on first use, so routes that do
    not need it pay nothing. It is rebuilt per request, which keeps it in step
    with CRUD edits at the cost of an O(B * m^2) build each time."""
    return AlgorithmService(repo, repo.logger)
