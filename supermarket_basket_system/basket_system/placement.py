"""Store-layout insights: which items to shelve together (docs/ROLES_LOGIN_DEALS.md section 5).

Agrawal and Srikant name store layout as one use of association rules [R25, p. 487].
This module turns the co-occurrence graph into layout suggestions for a manager.

1. Candidate links. A pair (A, B) is a candidate when at least ``min_co_baskets``
   baskets hold both (so a handful of baskets cannot look like a pattern) and
   its lift is at least ``min_lift``. Links are ranked by *lift*, not by count,
   because count mostly measures popularity: whole milk co-occurs with nearly
   everything only because it is in a quarter of all baskets [R26].

2. Zones: Kruskal's algorithm with a size cap. Links are taken strongest first;
   each one joins the zones of its two items unless they are already one zone
   or the joined zone would exceed ``max_zone_size`` (roughly what fits in one
   bay or end of aisle). Zones are tracked with a disjoint-set forest
   (union-find, union by size + path compression) [R36]. Without the cap this
   is exactly a maximum spanning forest; with it, it is single-linkage
   clustering stopped at a size limit, so no single "everything" zone forms.

3. Anchors: the items in the most baskets (from the item counts). Shoppers come
   for them anyway, so where they sit decides which aisles people walk past.
   Whether to put them together (convenience) or apart (exposure to more
   aisles) is a choice the store should trial; the data alone cannot say.

Complexity, with V items, E graph edges, L <= E candidate links, k results:
  filtering O(E); sorting L links O(L log L); union-find O(L * alpha(V)),
  where alpha is the inverse Ackermann function (at most 4 in practice);
  anchors O(V log k) with the bounded heap. Space O(V + L).
"""

from __future__ import annotations

from dataclasses import dataclass

from .structures import ItemCooccurrenceGraph
from .structures.top_k_heap import TopKHeap


class DisjointSet:
    """Union-find over hashable keys. ``find`` is amortised O(alpha(n))."""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}
        self._size: dict[str, int] = {}

    def add(self, x: str) -> None:
        if x not in self._parent:
            self._parent[x], self._size[x] = x, 1

    def find(self, x: str) -> str:
        root = x
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[x] != root:  # path compression: point every visited node at the root
            self._parent[x], x = root, self._parent[x]
        return root

    def size(self, x: str) -> int:
        return self._size[self.find(x)]

    def union(self, a: str, b: str) -> str:
        """Join the sets of a and b (smaller under larger). Returns the new root."""
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return ra
        if self._size[ra] < self._size[rb]:
            ra, rb = rb, ra
        self._parent[rb] = ra
        self._size[ra] += self._size[rb]
        return ra

    def groups(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for x in self._parent:
            out.setdefault(self.find(x), []).append(x)
        return out


@dataclass(frozen=True)
class Link:
    item_a: str
    item_b: str
    co_baskets: int
    lift: float
    confidence_a_to_b: float
    confidence_b_to_a: float


class LayoutAdvisor:
    def __init__(self, graph: ItemCooccurrenceGraph) -> None:
        self.g = graph

    def links(self, min_co_baskets: int = 20, min_lift: float = 1.1) -> list[Link]:
        """Candidate pairs, strongest lift first (ties: more shared baskets, then name)."""
        g = self.g
        found = [Link(a, b, w, round(g.lift(a, b), 3), round(g.confidence(a, b), 4), round(g.confidence(b, a), 4))
                 for a, b, w in g.edges(min_co_baskets) if g.lift(a, b) >= min_lift]
        return sorted(found, key=lambda link: (-link.lift, -link.co_baskets, link.item_a, link.item_b))

    def zones(self, links: list[Link], max_zone_size: int = 6) -> list[dict]:
        """Group linked items into zones of at most ``max_zone_size`` (see module notes)."""
        if max_zone_size < 2:
            raise ValueError("A zone needs room for at least 2 items")
        sets = DisjointSet()
        used: list[Link] = []
        for link in links:  # already strongest first
            sets.add(link.item_a)
            sets.add(link.item_b)
            ra, rb = sets.find(link.item_a), sets.find(link.item_b)
            if ra != rb and sets.size(ra) + sets.size(rb) <= max_zone_size:
                sets.union(ra, rb)
                used.append(link)
        members = {root: sorted(items) for root, items in sets.groups().items() if len(items) > 1}
        joined: dict[str, list[Link]] = {}
        for link in used:
            joined.setdefault(sets.find(link.item_a), []).append(link)
        zones = []
        for root, items in members.items():
            zone_links = joined[root]
            zones.append({
                "items": items,
                "links": [link.__dict__ for link in zone_links],
                "mean_lift": round(sum(link.lift for link in zone_links) / len(zone_links), 3),
                # Baskets that contain at least one item of the zone would need the item counts per basket;
                # the strongest single item's count is a cheap lower bound on how many baskets the zone touches.
                "reach_at_least": max(self.g.item_baskets(i) for i in items),
            })
        zones.sort(key=lambda z: (-len(z["items"]), -z["mean_lift"], z["items"]))
        return [{"zone": n, **z} for n, z in enumerate(zones, start=1)]

    def anchors(self, k: int = 5) -> list[dict]:
        """Items in the most baskets, with their share of all baskets."""
        n = self.g.n_baskets or 1
        top = TopKHeap.top_k(((self.g.item_baskets(i), i) for i in self.g.items()), k)
        return [{"item": item, "baskets": int(count), "share": round(count / n, 4)} for item, count in top]

    def report(self, min_co_baskets: int = 20, min_lift: float = 1.1, max_zone_size: int = 6,
               k: int = 15) -> dict:
        links = self.links(min_co_baskets, min_lift)
        zones = self.zones(links, max_zone_size)
        zoned = {i for z in zones for i in z["items"]}
        return {
            "baskets": self.g.n_baskets,
            "items": self.g.node_count,
            "candidate_links": len(links),
            "items_in_zones": len(zoned),
            "pairs": [link.__dict__ for link in links[:k]],
            "zones": zones,
            "anchors": self.anchors(5),
        }
