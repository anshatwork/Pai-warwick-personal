"""Endpoints backed by the hand-written structures: the co-occurrence graph
(adjacency map), the top-k heap, BFS and Apriori. Routes only validate input
and translate unknown items into 404s; the algorithms live in basket_system."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from basket_system.algorithm_service import AlgorithmService
from basket_system.data_cleaner import DataCleaner

from ..dependencies import get_algorithms
from ..schemas import AlsoBought, Benchmark, Cluster, HubItem, ItemPair, Itemset, PairCheck, Recommendation, RelatedItem

router = APIRouter(tags=["algorithms"])

Ranking = Literal["count", "confidence", "lift", "excess"]
PairRanking = Literal["count", "lift", "excess"]  # confidence is one-directional, so not for pairs


def _known(algorithms: AlgorithmService, *items: str) -> list[str]:
    """Normalise names the same way the cleaner did and 404 on any unknown one,
    so the frontend can tell 'no such product' apart from 'no associations'."""
    names = [DataCleaner.normalise_item(i) for i in items]
    missing = [n for n in names if n not in algorithms.graph]
    if missing:
        raise HTTPException(404, f"Unknown item(s): {', '.join(missing)}")
    return names


@router.get("/items/{item:path}/also-bought", response_model=list[AlsoBought])
def also_bought(
    item: str,
    k: int = Query(10, ge=1, le=100),
    by: Ranking = Query("excess", description="excess (default) = shared baskets above chance"),
    min_baskets: int = Query(1, ge=1, description="ignore partners sharing fewer baskets"),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> list[dict]:
    """Items bought with `item`, strongest association first by default. O(d log k), d = neighbours."""
    _known(algorithms, item)
    return algorithms.also_bought(item, k, by, min_baskets).to_dict(orient="records")


@router.get("/items/{item:path}/related", response_model=list[RelatedItem])
def related_items(
    item: str,
    depth: int = Query(2, ge=1, le=4),
    min_weight: int = Query(10, ge=1),
    above_chance: bool = Query(True, description="follow only pairs with lift > 1"),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> list[dict]:
    """Breadth-first search over edges with at least `min_weight` shared baskets,
    and lift > 1 unless above_chance=false. O(V + E)."""
    _known(algorithms, item)
    return algorithms.related_items_bfs(item, depth, min_weight, above_chance).to_dict(orient="records")


@router.get("/recommendations", response_model=list[Recommendation])
def recommendations(
    items: list[str] = Query(..., min_length=1, max_length=20, description="repeat: ?items=a&items=b"),
    k: int = Query(10, ge=1, le=100),
    by: Ranking = "excess",
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> list[dict]:
    """'Customers who bought these also bought ...', ranked by the mean of `by`
    over the basket's items (default: shared baskets above chance)."""
    _known(algorithms, *items)
    return algorithms.recommend(items, k, by).to_dict(orient="records")


@router.get("/pairs/top", response_model=list[ItemPair])
def top_pairs(
    k: int = Query(10, ge=1, le=100),
    min_baskets: int = Query(1, ge=1),
    by: PairRanking = Query("count", description="count = most common; excess / lift = strongest association"),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> list[dict]:
    """Top two-item bundles via the top-k heap. O(E log k)."""
    return algorithms.top_pairs(k, min_baskets, by).to_dict(orient="records")


@router.get("/pairs/check", response_model=PairCheck)
def pair_check(
    a: str = Query(..., min_length=1),
    b: str = Query(..., min_length=1),
    min_baskets: int = Query(3, ge=1),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> dict:
    """Are `a` and `b` often bought together? O(1) lookups in the adjacency map."""
    _known(algorithms, a, b)
    return algorithms.pair_check(a, b, min_baskets)


@router.get("/itemsets", response_model=list[Itemset])
def frequent_itemsets(
    min_support: int = Query(3, ge=1, description="minimum number of baskets"),
    max_size: int = Query(3, ge=2, le=4),
    top: int = Query(10, ge=1, le=100),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> list[dict]:
    """Frequent bundles of 2..max_size items found with Apriori."""
    return algorithms.frequent_itemsets(min_support, max_size, top).to_dict(orient="records")


@router.get("/graph/hubs", response_model=list[HubItem])
def hub_items(
    k: int = Query(10, ge=1, le=100),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> list[dict]:
    """Items linked to the most baskets' worth of other items (weighted degree)."""
    return algorithms.hub_items(k).to_dict(orient="records")


@router.get("/graph/clusters", response_model=list[Cluster])
def product_clusters(
    min_weight: int = Query(10, ge=1, description="minimum shared baskets for an edge to count"),
    above_chance: bool = Query(False, description="also require lift > 1"),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> list[Cluster]:
    """Connected groups of items when weak edges are ignored (iterative DFS)."""
    return [Cluster(cluster=i, size=len(c), items=c)
            for i, c in enumerate(algorithms.clusters(min_weight, above_chance), start=1)]


@router.get("/benchmarks", response_model=Benchmark)
def benchmarks(
    repeats: int = Query(3, ge=1, le=20, description="runs per operation; the fastest is reported"),
    k: int = Query(10, ge=1, le=100),
    algorithms: AlgorithmService = Depends(get_algorithms),
) -> dict:
    """Measured run time of each algorithm next to its Big-O, plus a check that
    the graph and the SQL self-join agree on every pair count. Timings depend on
    the machine, so quote them with the dataset size shown here."""
    return algorithms.benchmark(k=k, repeats=repeats)
