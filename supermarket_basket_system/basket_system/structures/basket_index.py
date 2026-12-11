"""Inverted index from each item to the baskets that contain it.

The co-occurrence graph only stores *pairs*, so for a basket of several items
it can only average pairwise scores (ItemCooccurrenceGraph.recommend). That
misses the real question: "of the baskets holding *all* of these items, what
else do they hold?". An inverted index answers it exactly, the same way a
search engine finds documents containing every query word.

Representation: ``dict[item, set[basket_id]]`` (the "postings") plus
``dict[basket_id, frozenset[item]]``. Memory O(total basket lines).

Complexities (s = items asked about, m = size of the smallest posting set,
H = baskets holding all s items, h = their total number of items):
  build ........................... O(total basket lines)
  baskets_with_all(items) ......... O(s log s + s * m): intersect the sets
                                    smallest first, so each step costs at most
                                    the size of the running result (<= m)
  recommend(items, k) ............. O(s * m + h + C log k), C = candidates
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from .top_k_heap import TopKHeap


class BasketIndex:
    def __init__(self) -> None:
        self._postings: dict[str, set[int]] = {}
        self._baskets: dict[int, frozenset[str]] = {}

    @classmethod
    def from_baskets(cls, baskets: Mapping[int, Iterable[str]]) -> BasketIndex:
        index = cls()
        for basket_id, items in baskets.items():
            unique = frozenset(items)
            if not unique:
                continue
            index._baskets[basket_id] = unique
            for item in unique:
                index._postings.setdefault(item, set()).add(basket_id)
        return index

    @property
    def n_baskets(self) -> int:
        return len(self._baskets)

    def __contains__(self, item: str) -> bool:
        return item in self._postings

    def baskets_with(self, item: str) -> int:
        return len(self._postings.get(item, ()))

    def baskets_with_all(self, items: Iterable[str]) -> set[int]:
        """Ids of the baskets that contain every item. Smallest set first."""
        postings = sorted((self._postings.get(i, set()) for i in set(items)), key=len)
        if not postings:
            return set()
        result = set(postings[0])
        for other in postings[1:]:
            result &= other
            if not result:
                break
        return result

    def recommend(self, seeds: Iterable[str], k: int = 5,
                  by: str = "excess") -> list[tuple[str, int, float, float, float]]:
        """Items most often found *with all the seeds together*, ranked by
        ``by``: 'excess' (default; how many more of those baskets hold them
        than chance predicts), 'count', 'confidence' or 'lift'.

        Returns (item, co_baskets, confidence, lift, excess) where, with
        H = baskets holding every seed:
          confidence = co_baskets / H              (exact P(item | all seeds))
          lift       = confidence / P(item)
          excess     = co_baskets - H * P(item)    (baskets above chance)
        Empty if no basket holds all the seeds.
        """
        seeds = set(seeds)
        hits = self.baskets_with_all(seeds)
        if not hits:
            return []
        counts: dict[str, int] = {}
        for basket_id in hits:
            for item in self._baskets[basket_id] - seeds:
                counts[item] = counts.get(item, 0) + 1
        n, h = self.n_baskets, len(hits)

        def excess(item: str) -> float:
            return counts[item] - h * self.baskets_with(item) / n

        def lift(item: str) -> float:
            return (counts[item] / h) / (self.baskets_with(item) / n)

        # confidence = count / h with h fixed, so it ranks exactly like count.
        score = {"excess": excess, "lift": lift, "count": counts.__getitem__,
                 "confidence": lambda c: counts[c] / h}.get(by)
        if score is None:
            raise ValueError(f"by must be one of count, confidence, lift, excess, not {by!r}")
        ranked = TopKHeap.top_k(((score(c), c) for c in counts), k)
        return [(c, counts[c], counts[c] / h, lift(c), excess(c)) for c, _ in ranked]
