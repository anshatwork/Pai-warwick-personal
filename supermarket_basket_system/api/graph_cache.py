"""Keeps the co-occurrence graph between requests.

Building the graph costs O(sum of m^2) over all baskets (m = items per basket),
so doing it for every request wastes time when the data has not changed.

The cache key is the SQLite *file change counter*: 4 bytes at offset 24 of the
database file that SQLite increments on every committed write (rollback-journal
mode, which this project uses). It is read straight from the file, so edits made
by another process, such as the CLI, invalidate the cache too. If the counter
cannot be read (no file yet), nothing is cached.

The graph is only read after it is built, so sharing one object between request
threads is safe. Two requests may build it at the same time; the last one wins.
"""

from __future__ import annotations

import struct
from pathlib import Path
from threading import Lock

from basket_system.structures import ItemCooccurrenceGraph


def change_counter(database: Path) -> int | None:
    """SQLite's file change counter, or None if the file is missing or too short."""
    try:
        with open(database, "rb") as handle:
            header = handle.read(28)
    except OSError:
        return None
    if len(header) < 28 or not header.startswith(b"SQLite format 3\x00"):
        return None
    return struct.unpack(">I", header[24:28])[0]


class GraphCache:
    def __init__(self) -> None:
        self._entries: dict[str, tuple[int, ItemCooccurrenceGraph]] = {}
        self._lock = Lock()
        self.hits = 0
        self.misses = 0

    def get(self, database: Path, counter: int | None) -> ItemCooccurrenceGraph | None:
        with self._lock:
            entry = self._entries.get(str(database))
            if counter is not None and entry and entry[0] == counter:
                self.hits += 1
                return entry[1]
            self.misses += 1
            return None

    def put(self, database: Path, counter: int | None, graph: ItemCooccurrenceGraph) -> None:
        if counter is None:
            return
        with self._lock:
            self._entries[str(database)] = (counter, graph)

    def clear(self) -> None:
        """Drop everything. Called after API writes so the next read rebuilds at once."""
        with self._lock:
            self._entries.clear()


graph_cache = GraphCache()
