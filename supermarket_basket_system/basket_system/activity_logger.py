"""User-activity and error logging.

Wraps the standard-library ``logging`` module [R14] so the rest of the
application logs through one object (dependency injection: classes receive a
logger instead of creating their own, which keeps them testable [R5]).
"""

from __future__ import annotations

import logging
from pathlib import Path


class ActivityLogger:
    def __init__(self, log_file: Path | None = None, name: str = "basket_system",
                 level: int = logging.INFO) -> None:
        self._logger = logging.getLogger(name)
        self._logger.setLevel(level)
        self._logger.propagate = False
        if not self._logger.handlers:
            fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s")
            if log_file is not None:
                log_file.parent.mkdir(parents=True, exist_ok=True)
                fh = logging.FileHandler(log_file, encoding="utf-8")
                fh.setFormatter(fmt)
                self._logger.addHandler(fh)
            else:
                self._logger.addHandler(logging.NullHandler())

    def action(self, message: str) -> None:
        """Record something the user did (menu choice, query, CRUD change)."""
        self._logger.info("USER  | %s", message)

    def info(self, message: str) -> None:
        self._logger.info("SYS   | %s", message)

    def warning(self, message: str) -> None:
        self._logger.warning(message)

    def error(self, message: str) -> None:
        self._logger.error(message)
