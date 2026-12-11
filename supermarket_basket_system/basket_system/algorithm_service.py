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

    def adopt_graph(self, graph: ItemCooccurrenceGraph) -> None:
        """Use a graph built earlier (the API keeps one between requests)."""
        self._graph = graph

    @property
    def built_graph(self) -> ItemCooccurrenceGraph | None:
        """The graph if it has been built, without triggering a build."""
        return self._graph

    def invalidate(self) -> None:
        self._graph = None

    @staticmethod
    def _norm(item: str) -> str:
        return DataCleaner.normalise_item(item)

    # ---- algorithm queries ---------------------------------------------------
    def also_bought(self, item: str, k: int = 10, by: str = "excess", min_co_baskets: int = 1) -> pd.DataFrame:
        """Partners of ``item`` ranked ``by`` count, confidence, lift or excess.
        The default, excess, puts items bought *more often than chance* first;
        by count the list is mostly the store's most popular items."""
        item = self._norm(item)
        g = self.graph
        rows = [{"item": n, "co_baskets": g.weight(item, n),
                 "confidence": round(g.confidence(item, n), 4),
                 "lift": round(g.lift(item, n), 3), "excess": round(g.excess(item, n), 2)}
                for n, _ in g.top_neighbours(item, k, by=by, min_weight=min_co_baskets)]
        return pd.DataFrame(rows, columns=["item", "co_baskets", "confidence", "lift", "excess"])

    def recommend(self, items: list[str], k: int = 10, by: str = "excess") -> pd.DataFrame:
        recs = self.graph.recommend([self._norm(i) for i in items], k, by=by)
        return pd.DataFrame([r.__dict__ for r in recs], columns=["item", "score", "co_baskets", "lift", "excess"])

    def top_pairs(self, k: int = 10, min_weight: int = 1, by: str = "count") -> pd.DataFrame:
        """Most common pairs (by='count') or strongest associations (by='excess' / 'lift')."""
        g = self.graph  # build first so the timing below measures only the query
        t0 = time.perf_counter()
        pairs = g.top_pairs(k, min_weight, by)
        self.timings["top_pairs_s"] = time.perf_counter() - t0
        return pd.DataFrame([{"item_a": a, "item_b": b, "baskets": g.weight(a, b),
                              "support": round(g.support(a, b), 5), "lift": round(g.lift(a, b), 3),
                              "excess": round(g.excess(a, b), 2)}
                             for (a, b), _ in pairs],
                            columns=["item_a", "item_b", "baskets", "support", "lift", "excess"])

    def association_summary(self, min_weight: int = 1) -> pd.DataFrame:
        """How many item pairs are bought together more, or less, often than
        chance. One pass over the edges, O(E)."""
        g = self.graph
        edges = list(g.edges(min_weight))
        above = sum(1 for a, b, _ in edges if g.lift(a, b) > 1)
        return pd.DataFrame([{"min_baskets": min_weight, "pairs": len(edges), "above_chance": above,
                              "at_or_below_chance": len(edges) - above,
                              "share_above_chance": round(above / len(edges), 4) if edges else 0.0}])

    def pair_check(self, a: str, b: str, min_baskets: int = 3) -> dict:
        a, b = self._norm(a), self._norm(b)
        g = self.graph
        return {"item_a": a, "item_b": b, "co_baskets": g.weight(a, b),
                "expected_co_baskets": round(g.expected(a, b), 2), "excess": round(g.excess(a, b), 2),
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

    def benchmark(self, k: int = 10, repeats: int = 3, min_support: int = 3, max_size: int = 3) -> dict:
        """Time each operation (best of ``repeats`` runs) and check that the graph
        and the SQL self-join count every item pair identically.

        Best-of-n is used because the fastest run is the one least disturbed by
        other work on the machine [R29]. Returns plain dicts for JSON.
        """
        baskets = self.repo.all_baskets()
        basket_sets = list(baskets.values())

        def best(fn) -> float:
            runs = []
            for _ in range(repeats):
                t0 = time.perf_counter()
                fn()
                runs.append(time.perf_counter() - t0)
            return min(runs)

        graph = ItemCooccurrenceGraph.from_baskets(basket_sets)
        hub = next(iter(graph.most_connected(1)), (None, 0))[0]
        a, b = next(((x, y) for x, y, _ in graph.edges()), (None, None))
        cases = [
            ("graph build", "O(sum m^2), m = items per basket",
             lambda: ItemCooccurrenceGraph.from_baskets(basket_sets)),
            ("top-k pairs (heap)", "O(E log k)", lambda: graph.top_pairs(k)),
            ("also bought (heap)", "O(d log k), d = neighbours of the item",
             lambda: graph.top_neighbours(hub, k) if hub else None),
            ("pair check", "O(1)", lambda: graph.often_bought_together(a, b) if a else None),
            ("related items (BFS)", "O(V + E)", lambda: graph.bfs_related(hub, 2) if hub else None),
            ("frequent itemsets (Apriori)", "O(N * C(b', size)), b' = frequent items per basket",
             lambda: apriori_frequent_itemsets(basket_sets, min_support, max_size)),
            ("SQL self-join top pairs", "O(sum m^2) on every run", lambda: self.repo.sql_top_pairs(k)),
        ]
        operations = [{"operation": name, "complexity": big_o, "best_seconds": round(best(fn), 6)}
                      for name, big_o, fn in cases]

        # Agreement check: compare *every* pair, not just the top k, so ties at the cut-off cannot differ.
        sql = self.repo.sql_top_pairs(max(graph.edge_count, 1))
        sql_counts = {(r.item_a, r.item_b): int(r.baskets) for r in sql.itertuples()}
        graph_counts = {(x, y): int(w) for x, y, w in graph.edges()}
        return {
            "baskets": graph.n_baskets, "items": graph.node_count, "pairs": graph.edge_count,
            "repeats": repeats, "operations": operations,
            "graph_matches_sql": graph_counts == sql_counts, "pairs_compared": len(graph_counts),
        }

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
