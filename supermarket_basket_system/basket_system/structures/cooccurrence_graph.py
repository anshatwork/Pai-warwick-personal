"""Weighted, undirected item co-occurrence graph (brief: Option A).

Representation: an adjacency map, ``dict[item, dict[neighbour, weight]]``
[R21][R22]. Each node is a product; an edge (a, b) with weight w means a and
b appeared together in w baskets. Per-node basket counts are stored too, so
support / confidence / lift can be computed without rescanning data [R24][R25].

Adjacency map or adjacency matrix?
  An adjacency map stores only existing edges: O(V + E) memory, O(1) average
  edge lookup because Python dicts are hash tables [R23], and neighbours of an
  item listed in O(deg). A matrix needs O(V^2) memory and O(V) to list one
  item's neighbours, but also has O(1) lookup.
  The module dataset is *not* sparse: 167 items and 6,260 of the 13,861
  possible pairs, a density of 0.45 (see ``density``). At that size a 167 x 167
  matrix (about 28,000 cells) would work equally well, so the map is not chosen
  for memory here. It is kept because (a) items are looked up by name with no
  name-to-index table, (b) new items from CRUD edits need no matrix resize, and
  (c) it scales to real catalogues, where tens of thousands of products make a
  matrix of 10^8+ cells mostly zeros. The useful structure is also much sparser
  than the raw graph: only 1,098 pairs share 3+ baskets *and* have lift > 1
  (density 0.08), which is why bfs_related and connected_components can
  follow only above-chance edges (``min_lift``).

Complexities (V = items, E = edges, b = items in one basket, N = baskets):
  add_basket / remove_basket ...... O(b^2)       (every pair in the basket)
  rename_item ..................... O(deg(item))
  build from N baskets ............ O(sum of b^2) ~ O(N * b_avg^2)
  weight(a, b) / often_bought ..... O(1) average
  top_neighbours(item, k) ......... O(deg(item) * log k)
  recommend(itemset, k) ........... O(sum of deg(seed) + C log k)
  top_pairs(k) .................... O(E log k)
  bfs_related ..................... O(V + E) search, O(R log R) to order the R results [R22]
  connected_components (DFS) ...... O(V + E)                [R22]

Metrics (Agrawal, Imielinski & Swami, 1993 [R24]; lift: Tan et al., 2019 [R26]):
  support(A,B)      = baskets with A and B / N
  confidence(A->B)  = baskets with A and B / baskets with A
  lift(A,B)         = confidence(A->B) / support(B); >1 means bought together
                      more often than chance, 1 means independent.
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

    def rename_item(self, old: str, new: str) -> None:
        """Give a node a new name, keeping its edges and counts. O(deg(old)):
        each neighbour's dict entry is moved once."""
        if old not in self._adj or old == new:
            return
        if new in self._adj:
            raise ValueError(f"An item called '{new}' is already in the graph")
        neighbours = self._adj.pop(old)
        for nbr in neighbours:
            self._adj[nbr][new] = self._adj[nbr].pop(old)
        self._adj[new] = neighbours
        self._item_baskets[new] = self._item_baskets.pop(old)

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

    @property
    def density(self) -> float:
        """Share of possible pairs that are edges: E / (V(V-1)/2). O(V)."""
        v = self.node_count
        return self.edge_count / (v * (v - 1) / 2) if v > 1 else 0.0

    def _keep(self, a: str, b: str, w: int, min_weight: int, min_lift: float | None) -> bool:
        """Edge filter for the traversals: enough shared baskets and, if
        min_lift is given, lift above it (min_lift=1.0 = above chance). O(1)."""
        return w >= min_weight and (min_lift is None or self.lift(a, b) > min_lift)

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

    def often_bought_together(self, a: str, b: str, min_baskets: int = 3,
                              min_lift: float = 1.0) -> bool:
        """Brief query: 'quickly identify whether two items are often co-purchased'. O(1)."""
        return self.weight(a, b) >= min_baskets and self.lift(a, b) > min_lift

    # ---- ranking algorithms (heap-based) -----------------------------------
    def top_neighbours(self, item: str, k: int = 5, by: str = "count") -> list[tuple[str, float]]:
        """'Which items are most frequently bought together with bread?'"""
        scorer = {
            "count": lambda n, w: w,
            "confidence": lambda n, w: self.confidence(item, n),
            "lift": lambda n, w: self.lift(item, n),
        }[by]
        return TopKHeap.top_k(((scorer(n, w), n) for n, w in self._adj.get(item, {}).items()), k)

    def top_pairs(self, k: int = 3, min_weight: int = 1) -> list[tuple[tuple[str, str], float]]:
        """'Top three most common product bundles' (pairs). O(E log k)."""
        return TopKHeap.top_k(((w, (a, b)) for a, b, w in self.edges(min_weight)), k)

    def most_connected(self, k: int = 10, weighted: bool = True) -> list[tuple[str, float]]:
        """Hub items: highest (weighted) degree centrality. O(V + E) + O(V log k)."""
        def degree(n: str) -> float:
            return sum(self._adj[n].values()) if weighted else len(self._adj[n])
        return TopKHeap.top_k(((degree(n), n) for n in self._adj), k)

    def recommend(self, seeds: Iterable[str], k: int = 5, min_co_baskets: int = 1) -> list[Recommendation]:
        """'Customers who bought X (and Y) also bought ...'

        Score = mean over seeds of confidence(seed -> candidate). This is a
        pairwise approximation: exact itemset confidence would need the
        baskets containing *all* seeds (see apriori_frequent_itemsets).
        """
        seeds = [s for s in dict.fromkeys(seeds) if s in self._adj]
        if not seeds:
            return []
        score: dict[str, float] = {}
        co: dict[str, int] = {}
        best_lift: dict[str, float] = {}
        for seed in seeds:
            for cand, w in self._adj[seed].items():
                if cand in seeds:
                    continue
                score[cand] = score.get(cand, 0.0) + self.confidence(seed, cand)
                co[cand] = co.get(cand, 0) + w
                best_lift[cand] = max(best_lift.get(cand, 0.0), self.lift(seed, cand))
        ranked = TopKHeap.top_k(((s / len(seeds), c) for c, s in score.items()
                                 if co[c] >= min_co_baskets), k)
        return [Recommendation(c, round(s, 4), co[c], round(best_lift[c], 3)) for c, s in ranked]

    # ---- traversal algorithms ---------------------------------------------
    def bfs_related(self, start: str, max_depth: int = 2, min_weight: int = 1,
                    min_lift: float | None = None) -> list[tuple[str, int]]:
        """Breadth-first search from ``start`` following only edges with weight
        >= min_weight (and lift > min_lift if given). Returns (item, hops) for
        every item reached [R22][R27]. Because the graph is dense, following
        every edge reaches almost every item in two hops; min_lift=1.0 keeps
        only pairs bought together more often than chance.

        Depth 1 = bought directly with start; depth 2 = bought with something
        that is bought with start (a 'friend of a friend' association).

        Complexity: the traversal visits each reachable node once and scans its
        adjacency dict once, so it is O(V + E) with V, E = nodes and edges
        reached. Hop counts are shortest-path lengths, so they do not depend on
        the order neighbours are scanned in. Only the *output* is then sorted
        (nearest first; within a level, strongest link to ``start``, then most
        popular, then by name), which costs O(R log R) for R <= V results.
        Sorting each neighbour list during the search, as an earlier version
        did, would make the search itself O(V + E log D), D = largest degree.
        """
        if start not in self._adj:
            return []
        hops = {start: 0}
        queue: deque[str] = deque([start])
        while queue:
            node = queue.popleft()                 # O(1) with deque
            depth = hops[node]
            if depth == max_depth:
                continue
            for nbr, w in self._adj[node].items():
                if nbr not in hops and self._keep(node, nbr, w, min_weight, min_lift):
                    hops[nbr] = depth + 1
                    queue.append(nbr)
        del hops[start]
        order = sorted(hops, key=lambda n: (hops[n], -self.weight(start, n), -self.item_baskets(n), n))
        return [(n, hops[n]) for n in order]

    def connected_components(self, min_weight: int = 1, min_lift: float | None = None) -> list[list[str]]:
        """Groups of items linked by strong edges, via iterative depth-first
        search with an explicit stack (avoids Python's recursion limit) [R22].
        With a high min_weight, or min_lift=1.0, this finds natural 'product
        clusters'. O(V + E) for the search, plus sorting the output."""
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
                    if nbr not in seen and self._keep(node, nbr, w, min_weight, min_lift):
                        seen.add(nbr)
                        stack.append(nbr)
            components.append(sorted(comp))
        return sorted(components, key=lambda c: (-len(c), c[0]))
