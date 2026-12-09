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

from .graph_cache import change_counter, graph_cache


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


def get_algorithms(
    repo: BasketRepository = Depends(get_repository),
    config: AppConfig = Depends(get_config),
) -> Iterator[AlgorithmService]:
    """The graph is built lazily, only if the route uses it. A graph built for
    an earlier request is reused while the database file is unchanged, and
    stored afterwards if this request had to build it (see graph_cache.py)."""
    service = AlgorithmService(repo, repo.logger)
    counter = change_counter(config.database)  # read after get_repository has created any missing tables
    cached = graph_cache.get(config.database, counter)
    if cached is not None:
        service.adopt_graph(cached)
    yield service
    if cached is None and service.built_graph is not None:
        graph_cache.put(config.database, counter, service.built_graph)
