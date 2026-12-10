"""Charts saved as PNG files with matplotlib [R30].

The co-occurrence network uses NetworkX for layout if installed [R31],
otherwise a simple circular layout computed with trigonometry, so the core
system has no hard dependency on a graph library. Edge width is proportional
to the ranking score and the strongest edges are highlighted, as the brief asks.

By default the network shows the pairs most *above chance* (excess, see
cooccurrence_graph.py), not the pairs with the most shared baskets: on the
module dataset those are all below chance (lift < 1) and only show which
items are popular.
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only; works without a display [R30]
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .structures import ItemCooccurrenceGraph  # noqa: E402

try:  # optional dependency
    import networkx as nx  # type: ignore
except ImportError:  # pragma: no cover
    nx = None


class VisualisationService:
    def __init__(self, output_dir: Path) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def _save(self, fig, name: str) -> Path:
        path = self.output_dir / f"{name}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

    def bar_top_items(self, df: pd.DataFrame, title: str = "Most frequently purchased items") -> Path:
        fig, ax = plt.subplots(figsize=(9, 5))
        data = df.iloc[::-1]  # largest bar at the top
        ax.barh(data["item_name"], data["baskets_containing"], color="#4C72B0")
        ax.set(title=title, xlabel="Baskets containing item", ylabel="")
        return self._save(fig, "top_items")

    def bar_active_members(self, df: pd.DataFrame) -> Path:
        fig, ax = plt.subplots(figsize=(9, 5))
        ax.bar(df["member_id"].astype(str), df["baskets"], color="#55A868")
        ax.set(title="Most active members", xlabel="Member number", ylabel="Baskets")
        ax.tick_params(axis="x", rotation=45)
        return self._save(fig, "active_members")

    def line_activity(self, df: pd.DataFrame, period: str = "month") -> Path:
        fig, ax = plt.subplots(figsize=(10, 4.5))
        ax.plot(df["period"], df["baskets"], marker="o", color="#C44E52")
        ax.set(title=f"Baskets per {period}", xlabel=period.capitalize(), ylabel="Baskets")
        step = max(1, len(df) // 12)
        ax.set_xticks(range(0, len(df), step))
        ax.set_xticklabels(df["period"].iloc[::step], rotation=45, ha="right")
        ax.grid(alpha=0.3)
        return self._save(fig, f"activity_{period}")

    def hist_basket_sizes(self, sizes: pd.Series) -> Path:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        bins = range(1, int(sizes.max()) + 2) if len(sizes) else 10
        ax.hist(sizes, bins=bins, align="left", rwidth=0.85, color="#8172B2")
        ax.set(title="Basket size distribution", xlabel="Distinct items in basket", ylabel="Baskets")
        return self._save(fig, "basket_sizes")

    @staticmethod
    def select_edges(graph: ItemCooccurrenceGraph, max_edges: int = 25, focus_item: str | None = None,
                     rank_by: str = "excess") -> list[tuple[str, str, float]]:
        """The edges to draw as (a, b, score), strongest first. With rank_by
        'excess' or 'lift' only pairs above chance qualify. O(E log E)."""
        edges = [(a, b, float(w) if rank_by == "count" else graph.score(a, b, rank_by))
                 for a, b, w in graph.edges() if not focus_item or focus_item in (a, b)]
        if rank_by != "count":
            threshold = 1.0 if rank_by == "lift" else 0.0
            edges = [e for e in edges if e[2] > threshold]
        edges.sort(key=lambda e: (-e[2], e[0], e[1]))
        return edges[:max_edges]

    def network(self, graph: ItemCooccurrenceGraph, max_edges: int = 25, highlight: int = 5,
                focus_item: str | None = None, rank_by: str = "excess") -> Path:
        """Draw the strongest edges (optionally only those touching ``focus_item``),
        ranked by ``rank_by``: excess (default), lift or count."""
        edges = self.select_edges(graph, max_edges, focus_item, rank_by)
        fig, ax = plt.subplots(figsize=(11, 9))
        if not edges:
            ax.text(0.5, 0.5, "No edges to draw", ha="center")
            return self._save(fig, "cooccurrence_network")

        nodes = sorted({n for a, b, _ in edges for n in (a, b)})
        pos = self._layout(nodes, edges)
        w_max = max(w for *_, w in edges)
        strongest = {(a, b) for a, b, _ in edges[:highlight]}
        for a, b, w in edges:
            hot = (a, b) in strongest
            ax.plot([pos[a][0], pos[b][0]], [pos[a][1], pos[b][1]],
                    color="#D62728" if hot else "#999999", alpha=0.9 if hot else 0.5,
                    linewidth=0.8 + 5 * w / w_max, zorder=1)
        sizes = [100 + 900 * graph.item_baskets(n) / max(graph.item_baskets(m) for m in nodes) for n in nodes]
        ax.scatter([pos[n][0] for n in nodes], [pos[n][1] for n in nodes], s=sizes,
                   color="#1F77B4", zorder=2)
        for n in nodes:
            ax.annotate(n, pos[n], xytext=(0, 9), textcoords="offset points", ha="center", fontsize=8)
        title = "Item co-occurrence network"
        if focus_item:
            title += f" around '{focus_item}'"
        measure = {"excess": "shared baskets above chance", "lift": "lift", "count": "shared baskets"}[rank_by]
        ax.set_title(f"{title}\n(top {len(edges)} edges by {measure}; red = {highlight} strongest; "
                     "node size = popularity)")
        ax.axis("off")
        return self._save(fig, "cooccurrence_network")

    @staticmethod
    def _layout(nodes: list[str], edges: list[tuple[str, str, int]]) -> dict[str, tuple[float, float]]:
        if nx is not None:
            g = nx.Graph()
            g.add_weighted_edges_from(edges)
            # Spring layout pushes separate components to the corners, so only
            # use it when the drawn subgraph is connected.
            if nx.is_connected(g):
                layout = nx.spring_layout(g, seed=42, weight="weight", k=2 / math.sqrt(len(nodes)))
                return {k: (float(v[0]), float(v[1])) for k, v in layout.items()}
        order = VisualisationService.ring_order(nodes, edges)
        step = 2 * math.pi / len(order)
        return {n: (math.cos(i * step), math.sin(i * step)) for i, n in enumerate(order)}

    @staticmethod
    def ring_order(nodes: list[str], edges: list[tuple[str, str, float]]) -> list[str]:
        """Nodes in depth-first order over the drawn edges, so linked items sit
        next to each other on the ring and lines cross less. Components are
        visited largest first. O(V + E) plus sorting each neighbour list."""
        adj: dict[str, list[str]] = {n: [] for n in nodes}
        for a, b, _ in edges:
            adj[a].append(b)
            adj[b].append(a)
        start_order = sorted(nodes, key=lambda n: (-len(adj[n]), n))
        seen: set[str] = set()
        order: list[str] = []
        for root in start_order:
            if root in seen:
                continue
            stack = [root]
            seen.add(root)
            while stack:
                node = stack.pop()
                order.append(node)
                for nbr in sorted(adj[node], reverse=True):  # pops alphabetically
                    if nbr not in seen:
                        seen.add(nbr)
                        stack.append(nbr)
        return order
