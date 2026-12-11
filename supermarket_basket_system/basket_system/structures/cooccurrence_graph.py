"""Weighted, undirected item co-occurrence graph (brief: Option A).

Representation: an adjacency map, ``dict[item, dict[neighbour, weight]]``
[R21][R22]. Each node is a product; an edge (a, b) with weight w means a and
b appeared together in w baskets. Per-node basket counts are stored too, so
support / confidence / lift can be computed without rescanning data [R24][R25].

Why an adjacency map rather than an adjacency matrix?
  With ~170 products a matrix would be fine, but real product catalogues have
  tens of thousands of items and most pairs are never bought together, so the
  graph is *sparse*. An adjacency map stores only existing edges: O(V + E)
  memory instead of O(V^2), and still O(1) average edge lookup because Python
  dicts are hash tables [R23].

Complexities (V = items, E = edges, b = items in one basket, N = baskets):
  add_basket / remove_basket ...... O(b^2)       (every pair in the basket)
  build from N baskets ............ O(sum of b^2) ~ O(N * b_avg^2)
  weight / lift / excess / score .. O(1) average
  top_neighbours(item, k) ......... O(deg(item) * log k)
  recommend(itemset, k) ........... O(sum of deg(seed) + C log k)
  top_pairs(k) .................... O(E log k)
  bfs_related ..................... O(V + E)                [R22]
  connected_components (DFS) ...... O(V + E)                [R22]

Metrics (Agrawal, Imielinski & Swami, 1993 [R24]; lift: Tan et al., 2019 [R26];
excess: the count form of leverage, Piatetsky-Shapiro, 1991 [R36]):
  support(A,B)      = baskets with A and B / N
  confidence(A->B)  = baskets with A and B / baskets with A
  lift(A,B)         = confidence(A->B) / support(B); >1 means bought together
                      more often than chance, 1 means independent.
  expected(A,B)     = baskets with A * baskets with B / N, the shared baskets
                      if A and B were bought independently
  excess(A,B)       = baskets with A and B - expected(A,B): how many baskets
                      above (or below) chance the pair is.

Why rank by excess? On the module dataset the pairs with the most shared
baskets (whole milk + other vegetables, 222) all have lift < 1: they are just
the two most popular items. Ranking by lift alone has the opposite problem:
a pair seen in 3 baskets can reach lift 10+ by luck. Excess is large only when
a pair is both frequent *and* above chance, so it needs no support threshold.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations

from .top_k_heap import TopKHeap


@dataclass(frozen=True)
class Recommendation:
    item: str
    score: float          # average confidence across the seed items
    co_baskets: int       # baskets containing the candidate with any seed
    lift: float           # lift against the strongest seed
    excess: float         # mean over seeds of shared baskets above chance


RANKINGS = ("count", "confidence", "lift", "excess")


def check_ranking(by: str) -> None:
    if by not in RANKINGS:
        raise ValueError(f"by must be one of {', '.join(RANKINGS)}")


class ItemCooccurrenceGraph:
    def __init__(self) -> None:
        self._adj: dict[str, dict[str, int]] = {}
        self._item_baskets: dict[str, int] = {}
        self._n_baskets = 0

    # ---- construction / incremental update ------------------------------
    @classmethod
    def from_baskets(cls, baskets: Iterable[Iterable[str]]) -> ItemCooccurrenceGraph:
        graph = cls()
        for basket in baskets:
            graph.add_basket(basket)
        return graph

    def add_basket(self, items: Iterable[str]) -> None:
        unique = sorted(set(items))
        if not unique:
            return
        self._n_baskets += 1
        for item in unique:
            self._item_baskets[item] = self._item_baskets.get(item, 0) + 1
            self._adj.setdefault(item, {})
        for a, b in combinations(unique, 2):        # each unordered pair once
            self._adj[a][b] = self._adj[a].get(b, 0) + 1
            self._adj[b][a] = self._adj[b].get(a, 0) + 1

    def remove_basket(self, items: Iterable[str]) -> None:
        """Undo add_basket (used after a basket is deleted or edited)."""
        unique = sorted(set(items))
        if not unique:
            return
        if any(i not in self._item_baskets for i in unique):
            raise KeyError("Basket contains items that are not in the graph")
        self._n_baskets -= 1
        for a, b in combinations(unique, 2):
            for x, y in ((a, b), (b, a)):
                self._adj[x][y] -= 1
                if self._adj[x][y] == 0:
                    del self._adj[x][y]
        for item in unique:
            self._item_baskets[item] -= 1
            if self._item_baskets[item] == 0:
                del self._item_baskets[item]
                del self._adj[item]

    # ---- basic queries ---------------------------------------------------
    @property
    def n_baskets(self) -> int:
        return self._n_baskets

    @property
    def node_count(self) -> int:
        return len(self._adj)

    @property
    def edge_count(self) -> int:
        return sum(len(n) for n in self._adj.values()) // 2

    def __contains__(self, item: str) -> bool:
        return item in self._adj

    def items(self) -> list[str]:
        return sorted(self._adj)

    def neighbours(self, item: str) -> dict[str, int]:
        return dict(self._adj.get(item, {}))

    def item_baskets(self, item: str) -> int:
        return self._item_baskets.get(item, 0)

    def weight(self, a: str, b: str) -> int:
        return self._adj.get(a, {}).get(b, 0)

    def edges(self, min_weight: int = 1) -> Iterable[tuple[str, str, int]]:
        for a, nbrs in self._adj.items():
            for b, w in nbrs.items():
                if a < b and w >= min_weight:
                    yield a, b, w

    # ---- association metrics --------------------------------------------
    def support(self, a: str, b: str) -> float:
        return self.weight(a, b) / self._n_baskets if self._n_baskets else 0.0

    def confidence(self, a: str, b: str) -> float:
        base = self.item_baskets(a)
        return self.weight(a, b) / base if base else 0.0

    def lift(self, a: str, b: str) -> float:
        p_b = self.item_baskets(b) / self._n_baskets if self._n_baskets else 0.0
        return self.confidence(a, b) / p_b if p_b else 0.0

    def expected(self, a: str, b: str) -> float:
        """Shared baskets expected if a and b were bought independently. O(1)."""
        if not self._n_baskets:
            return 0.0
        return self.item_baskets(a) * self.item_baskets(b) / self._n_baskets

    def excess(self, a: str, b: str) -> float:
        """Shared baskets above chance (negative = below chance). O(1)."""
        return self.weight(a, b) - self.expected(a, b)

    def score(self, a: str, b: str, by: str = "count") -> float:
        """One number for ranking the pair (a, b); ``by`` is one of RANKINGS. O(1).
        Confidence is directional (a -> b); the others are symmetric."""
        if by == "count":
            return self.weight(a, b)
        if by == "confidence":
            return self.confidence(a, b)
        if by == "lift":
            return self.lift(a, b)
        check_ranking(by)
        return self.excess(a, b)

    def often_bought_together(self, a: str, b: str, min_baskets: int = 3,
                              min_lift: float = 1.0) -> bool:
        """Brief query: 'quickly identify whether two items are often co-purchased'. O(1)."""
        return self.weight(a, b) >= min_baskets and self.lift(a, b) > min_lift

    # ---- ranking algorithms (heap-based) -----------------------------------
    def top_neighbours(self, item: str, k: int = 5, by: str = "count",
                       min_weight: int = 1) -> list[tuple[str, float]]:
        """'Which items are most frequently bought together with bread?'

        ``by`` picks the ranking (see RANKINGS); ``min_weight`` drops partners
        that share fewer baskets, which matters for lift. O(d log k), d = deg(item).
        """
        check_ranking(by)
        return TopKHeap.top_k(((self.score(item, n, by), n)
                               for n, w in self._adj.get(item, {}).items() if w >= min_weight), k)

    def top_pairs(self, k: int = 3, min_weight: int = 1, by: str = "count") -> list[tuple[tuple[str, str], float]]:
        """'Top three most common product bundles' (pairs) with by='count', or
        the strongest associations with by='excess' / 'lift'. O(E log k)."""
        if by == "confidence":
            raise ValueError("confidence is directional; rank pairs by count, lift or excess")
        check_ranking(by)
        return TopKHeap.top_k(((w if by == "count" else self.score(a, b, by), (a, b))
                               for a, b, w in self.edges(min_weight)), k)

    def most_connected(self, k: int = 10, weighted: bool = True) -> list[tuple[str, float]]:
        """Hub items: highest (weighted) degree centrality. O(V + E) + O(V log k)."""
        def degree(n: str) -> float:
            return sum(self._adj[n].values()) if weighted else len(self._adj[n])
        return TopKHeap.top_k(((degree(n), n) for n in self._adj), k)

    def recommend(self, seeds: Iterable[str], k: int = 5, min_co_baskets: int = 1,
                  by: str = "confidence") -> list[Recommendation]:
        """'Customers who bought X (and Y) also bought ...'

        Score = mean over seeds of score(seed, candidate, by); a seed the
        candidate never shares a basket with adds 0 for confidence, lift and
        count, and its (negative) expected count for excess. by='excess'
        suggests items bought *more often than chance* with the basket, while
        confidence favours the most popular items. This is a pairwise approximation: exact itemset
        confidence would need the baskets containing *all* seeds.
        O(sum of deg(seed) + C log k), C = candidates.
        """
        seeds = [s for s in dict.fromkeys(seeds) if s in self._adj]
        if not seeds:
            return []
        check_ranking(by)
        candidates: set[str] = set()
        co: dict[str, int] = {}
        for seed in seeds:
            for cand, w in self._adj[seed].items():
                if cand not in seeds:
                    candidates.add(cand)
                    co[cand] = co.get(cand, 0) + w
        ranked = TopKHeap.top_k(((sum(self.score(s, c, by) for s in seeds) / len(seeds), c)
                                 for c in candidates if co[c] >= min_co_baskets), k)
        return [Recommendation(c, round(score, 4), co[c],
                               round(max(self.lift(s, c) for s in seeds), 3),
                               round(sum(self.excess(s, c) for s in seeds) / len(seeds), 2))
                for c, score in ranked]

    # ---- traversal algorithms ---------------------------------------------
    def bfs_related(self, start: str, max_depth: int = 2, min_weight: int = 1) -> list[tuple[str, int]]:
        """Breadth-first search from ``start`` following only edges with weight
        >= min_weight. Returns (item, hops) in visiting order [R22][R27].

        Depth 1 = bought directly with start; depth 2 = bought with something
        that is bought with start (a 'friend of a friend' association).
        """
        if start not in self._adj:
            return []
        visited = {start}
        order: list[tuple[str, int]] = []
        queue: deque[tuple[str, int]] = deque([(start, 0)])
        while queue:
            node, depth = queue.popleft()          # O(1) with deque
            if depth == max_depth:
                continue
            # strongest edges first, so the output is meaningful and deterministic
            for nbr, w in sorted(self._adj[node].items(), key=lambda kv: (-kv[1], kv[0])):
                if w >= min_weight and nbr not in visited:
                    visited.add(nbr)
                    order.append((nbr, depth + 1))
                    queue.append((nbr, depth + 1))
        return order

    def connected_components(self, min_weight: int = 1) -> list[list[str]]:
        """Groups of items linked by strong edges, via iterative depth-first
        search with an explicit stack (avoids Python's recursion limit) [R22].
        With a high min_weight this finds natural 'product clusters'."""
        seen: set[str] = set()
        components: list[list[str]] = []
        for root in sorted(self._adj):
            if root in seen:
                continue
            stack, comp = [root], []
            seen.add(root)
            while stack:
                node = stack.pop()
                comp.append(node)
                for nbr, w in self._adj[node].items():
                    if w >= min_weight and nbr not in seen:
                        seen.add(nbr)
                        stack.append(nbr)
            components.append(sorted(comp))
        return sorted(components, key=lambda c: (-len(c), c[0]))
