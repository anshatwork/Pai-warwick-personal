"""Bounded min-heap that keeps the k highest-scoring entries seen so far.

Why a heap? To find the top-k of n candidates:
  * sort everything:            O(n log n) time, O(n) extra memory
  * bounded min-heap of size k: O(n log k) time, O(k) extra memory
The smallest of the current top-k sits at the root (heap[0]); a new candidate
only enters if it beats that root, replacing it in O(log k) [R18][R19][R20].

Built on the standard-library ``heapq`` functions [R18], which implement a
binary min-heap stored in a plain list (children of i at 2i+1 and 2i+2).
"""

from __future__ import annotations

import heapq
from collections.abc import Hashable
from typing import Generic, TypeVar

T = TypeVar("T", bound=Hashable)


class _Desc:
    """Wrapper that reverses ordering, so ties on score keep the alphabetically
    *smaller* label (the heap evicts the "smallest" entry first)."""

    __slots__ = ("value",)

    def __init__(self, value) -> None:
        self.value = value

    def __lt__(self, other: _Desc) -> bool:
        return other.value < self.value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Desc) and self.value == other.value


class TopKHeap(Generic[T]):
    def __init__(self, k: int) -> None:
        if k <= 0:
            raise ValueError("k must be positive")
        self.k = k
        self._heap: list[tuple[float, _Desc]] = []

    def __len__(self) -> int:
        return len(self._heap)

    def push(self, score: float, item: T) -> None:
        """O(log k)."""
        entry = (score, _Desc(item))
        if len(self._heap) < self.k:
            heapq.heappush(self._heap, entry)
        elif self._heap[0] < entry:
            heapq.heapreplace(self._heap, entry)

    def peek_min(self) -> tuple[float, T] | None:
        """Lowest score currently in the top-k. O(1)."""
        if not self._heap:
            return None
        score, wrapped = self._heap[0]
        return score, wrapped.value

    def results(self) -> list[tuple[T, float]]:
        """Highest score first; ties broken alphabetically. O(k log k)."""
        ordered = sorted(self._heap, reverse=True)
        return [(wrapped.value, score) for score, wrapped in ordered]

    @classmethod
    def top_k(cls, scored_items, k: int) -> list[tuple[T, float]]:
        """Convenience: top_k(((score, item), ...), k)."""
        heap: TopKHeap[T] = cls(k)
        for score, item in scored_items:
            heap.push(score, item)
        return heap.results()
