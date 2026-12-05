"""Builds the advanced data structures from the database and exposes the
algorithms as DataFrame-returning methods for the UI and exporter.

Also times each build/query with ``time.perf_counter`` [R29] so the report can
show measured performance next to the Big-O analysis.
"""

from __future__ import annotations

import time

import pandas as pd

from .activity_logger import ActivityLogger
from .data_cleaner import DataCleaner
from .repository import BasketRepository
from .structures import ItemCooccurrenceGraph, apriori_frequent_itemsets


class AlgorithmService:
    def __init__(self, repository: BasketRepository, logger: ActivityLogger | None = None) -> None:
        self.repo = repository
        self.logger = logger or ActivityLogger()
        self._graph: ItemCooccurrenceGraph | None = None
        self.timings: dict[str, float] = {}

    # ---- structure lifecycle ------------------------------------------------
    @property
    def graph(self) -> ItemCooccurrenceGraph:
        if self._graph is None:
            self.rebuild()
        return self._graph  # type: ignore[return-value]

    def rebuild(self) -> ItemCooccurrenceGraph:
        """Call after bulk imports or CRUD changes so the graph matches the DB."""
        t0 = time.perf_counter()
        self._graph = ItemCooccurrenceGraph.from_baskets(self.repo.all_baskets().values())
        self.timings["graph_build_s"] = time.perf_counter() - t0
        self.logger.info(
            f"Graph built: {self._graph.node_count} nodes, {self._graph.edge_count} edges, "
            f"{self._graph.n_baskets} baskets in {self.timings['graph_build_s']:.3f}s")
        return self._graph

    def invalidate(self) -> None:
        self._graph = None

    @staticmethod
    def _norm(item: str) -> str:
        return DataCleaner.normalise_item(item)

    # ---- algorithm queries ---------------------------------------------------
    def also_bought(self, item: str, k: int = 10, by: str = "count") -> pd.DataFrame:
        item = self._norm(item)
        g = self.graph
        rows = [{"item": n, "co_baskets": g.weight(item, n),
                 "confidence": round(g.confidence(item, n), 4),
                 "lift": round(g.lift(item, n), 3)}
                for n, _ in g.top_neighbours(item, k, by=by)]
        return pd.DataFrame(rows, columns=["item", "co_baskets", "confidence", "lift"])

    def recommend(self, items: list[str], k: int = 10) -> pd.DataFrame:
        recs = self.graph.recommend([self._norm(i) for i in items], k)
        return pd.DataFrame([r.__dict__ for r in recs], columns=["item", "score", "co_baskets", "lift"])

    def top_pairs(self, k: int = 10, min_weight: int = 1) -> pd.DataFrame:
        g = self.graph  # build first so the timing below measures only the query
        t0 = time.perf_counter()
        pairs = g.top_pairs(k, min_weight)
        self.timings["top_pairs_s"] = time.perf_counter() - t0
        return pd.DataFrame([{"item_a": a, "item_b": b, "baskets": int(w),
                              "support": round(g.support(a, b), 5), "lift": round(g.lift(a, b), 3)}
                             for (a, b), w in pairs])

    def pair_check(self, a: str, b: str, min_baskets: int = 3) -> dict:
        a, b = self._norm(a), self._norm(b)
        g = self.graph
        return {"item_a": a, "item_b": b, "co_baskets": g.weight(a, b),
                "support": round(g.support(a, b), 5), "confidence_a_to_b": round(g.confidence(a, b), 4),
                "confidence_b_to_a": round(g.confidence(b, a), 4), "lift": round(g.lift(a, b), 3),
                "often_bought_together": g.often_bought_together(a, b, min_baskets)}

    def related_items_bfs(self, item: str, depth: int = 2, min_weight: int = 2) -> pd.DataFrame:
        return pd.DataFrame(self.graph.bfs_related(self._norm(item), depth, min_weight),
                            columns=["item", "hops_from_start"])

    def hub_items(self, k: int = 10) -> pd.DataFrame:
        return pd.DataFrame(self.graph.most_connected(k), columns=["item", "weighted_degree"])

    def clusters(self, min_weight: int) -> list[list[str]]:
        """Groups of 2+ items joined by edges of at least ``min_weight`` (DFS), largest first."""
        comps = [sorted(c) for c in self.graph.connected_components(min_weight) if len(c) > 1]
        return sorted(comps, key=lambda c: (-len(c), c))

    def product_clusters(self, min_weight: int) -> pd.DataFrame:
        comps = self.clusters(min_weight)
        return pd.DataFrame({"cluster": range(1, len(comps) + 1),
                             "size": [len(c) for c in comps],
                             "items": [", ".join(c) for c in comps]})

    def frequent_itemsets(self, min_support: int = 3, max_size: int = 3, top: int = 10) -> pd.DataFrame:
        t0 = time.perf_counter()
        baskets = list(self.repo.all_baskets().values())
        levels = apriori_frequent_itemsets(baskets, min_support, max_size)
        self.timings["apriori_s"] = time.perf_counter() - t0
        n = len(baskets) or 1
        rows = [{"size": size, "itemset": " + ".join(s), "baskets": c, "support": round(c / n, 5)}
                for size, level in levels.items() if size > 1 for s, c in level.items()]
        df = pd.DataFrame(rows, columns=["size", "itemset", "baskets", "support"])
        return (df.sort_values(["size", "baskets", "itemset"], ascending=[False, False, True])
                  .groupby("size", sort=False).head(top).reset_index(drop=True))
