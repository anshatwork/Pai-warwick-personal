import pytest

from basket_system.structures import ItemCooccurrenceGraph, TopKHeap, apriori_frequent_itemsets

BASKETS = [{"bread", "butter", "milk"}, {"bread", "butter"}, {"bread", "butter", "jam"}, {"milk"}]


@pytest.fixture
def graph():
    return ItemCooccurrenceGraph.from_baskets(BASKETS)


def test_heap_keeps_top_k_with_alphabetical_ties():
    data = [(5, "e"), (1, "a"), (9, "z"), (5, "b"), (7, "c")]
    assert TopKHeap.top_k(data, 3) == [("z", 9), ("c", 7), ("b", 5)]


def test_heap_rejects_bad_k():
    with pytest.raises(ValueError):
        TopKHeap(0)


def test_graph_counts(graph):
    assert graph.n_baskets == 4
    assert graph.weight("bread", "butter") == 3
    assert graph.weight("butter", "bread") == 3          # undirected
    # bread-butter, bread-milk, butter-milk, bread-jam, butter-jam
    assert graph.edge_count == 5
    assert set(graph.neighbours("bread")) == {"butter", "milk", "jam"}


def test_metrics(graph):
    assert graph.support("bread", "butter") == pytest.approx(3 / 4)
    assert graph.confidence("milk", "bread") == pytest.approx(1 / 2)
    assert graph.lift("bread", "butter") == pytest.approx(1 / (3 / 4))


def test_top_pairs_and_neighbours(graph):
    assert graph.top_pairs(1) == [(("bread", "butter"), 3)]
    assert graph.top_neighbours("bread", 1) == [("butter", 3)]


def test_recommend_excludes_seed(graph):
    recs = graph.recommend(["bread"], k=3)
    assert recs[0].item == "butter"
    assert all(r.item != "bread" for r in recs)


def test_bfs_and_components():
    g = ItemCooccurrenceGraph.from_baskets([{"a", "b"}, {"b", "c"}, {"x", "y"}])
    assert g.bfs_related("a", max_depth=1) == [("b", 1)]
    assert g.bfs_related("a", max_depth=2) == [("b", 1), ("c", 2)]
    assert g.connected_components() == [["a", "b", "c"], ["x", "y"]]


def test_remove_basket_is_inverse_of_add(graph):
    graph.remove_basket({"bread", "butter", "jam"})
    assert graph.weight("bread", "butter") == 2
    assert "jam" not in graph
    assert graph.n_baskets == 3


def test_add_basket_updates_the_graph_in_place(graph):
    """Task 2: the network must take new transactions without a rebuild."""
    graph.add_basket({"bread", "jam", "tea"})
    assert graph.n_baskets == 5
    assert graph.weight("bread", "jam") == 2           # was 1
    assert graph.weight("jam", "tea") == 1             # new edge
    assert graph.item_baskets("tea") == 1              # new node
    assert graph.lift("bread", "jam") == pytest.approx((2 / 4) / (2 / 5))


def test_add_basket_counts_each_item_once_and_ignores_empty(graph):
    graph.add_basket(["bread", "bread", "milk"])      # repeated item in one basket
    assert graph.weight("bread", "milk") == 2           # was 1, not 3
    assert graph.item_baskets("bread") == 4
    graph.add_basket([])
    assert graph.n_baskets == 5


def test_add_then_remove_restores_the_original_graph(graph):
    before = {i: graph.neighbours(i) for i in graph.items()}
    graph.add_basket({"bread", "milk", "eggs"})
    graph.remove_basket({"bread", "milk", "eggs"})
    assert {i: graph.neighbours(i) for i in graph.items()} == before
    assert graph.n_baskets == 4


def test_apriori():
    levels = apriori_frequent_itemsets(BASKETS, min_support_count=2, max_size=3)
    assert levels[1][("bread",)] == 3
    assert levels[2] == {("bread", "butter"): 3}
    assert 3 not in levels        # no triple appears in 2+ baskets


# A popular pair that is below chance (p + a) next to a rare pair that is far
# above it (x + y). N = 14 baskets; p is in 10, a in 5, x and y in 2.
POPULARITY_TRAP = [{"p"}] * 7 + [{"p", "a"}] * 3 + [{"a"}] * 2 + [{"x", "y"}] * 2


def test_expected_and_excess(graph):
    # bread and butter are each in 3 of 4 baskets: 3 * 3 / 4 = 2.25 expected, 3 seen.
    assert graph.expected("bread", "butter") == pytest.approx(2.25)
    assert graph.excess("bread", "butter") == pytest.approx(0.75)
    assert graph.excess("bread", "milk") == pytest.approx(1 - 3 * 2 / 4)   # below chance
    assert graph.excess("bread", "nothing") == 0


def test_count_ranks_popularity_but_excess_ranks_association():
    g = ItemCooccurrenceGraph.from_baskets(POPULARITY_TRAP)
    assert g.lift("a", "p") < 1                      # most shared baskets, yet below chance
    assert g.top_pairs(1, by="count") == [(("a", "p"), 3)]
    (pair, score), = g.top_pairs(1, by="excess")
    assert pair == ("x", "y") and score == pytest.approx(2 - 2 * 2 / 14)


def test_rankings_are_validated(graph):
    with pytest.raises(ValueError):
        graph.top_neighbours("bread", by="popularity")
    with pytest.raises(ValueError):
        graph.top_pairs(by="confidence")             # directional, so not a pair ranking


def test_min_weight_keeps_rare_pairs_out_of_lift_rankings(graph):
    # butter (3 baskets) and jam (1 basket) tie on lift 4/3; min_weight=2 drops the one-basket jam.
    assert graph.top_neighbours("bread", 1, by="lift")[0][0] == "butter"   # tie on lift 4/3, alphabetical
    assert [n for n, _ in graph.top_neighbours("bread", 5, by="lift", min_weight=2)] == ["butter"]


def test_recommend_by_excess_prefers_items_above_chance():
    g = ItemCooccurrenceGraph.from_baskets(POPULARITY_TRAP + [{"p", "x"}])
    assert g.recommend(["x"], k=1, by="count")[0].item == "y"
    by_excess = g.recommend(["a"], k=2, by="excess")
    assert by_excess[0].item == "p" and by_excess[0].excess < 0   # only partner, still reported honestly
    # Popularity trap: with confidence, a's best suggestion is p (3 of a's 5 baskets) though it is below chance.
    assert g.recommend(["a"], k=1)[0].item == "p"


def test_network_chart_draws_associations_not_popularity():
    from basket_system.visualisation import VisualisationService
    g = ItemCooccurrenceGraph.from_baskets(POPULARITY_TRAP)
    by_count = VisualisationService.select_edges(g, rank_by="count")
    assert by_count[0][:2] == ("a", "p")                       # most shared baskets, below chance
    by_excess = VisualisationService.select_edges(g)          # default
    assert [e[:2] for e in by_excess] == [("x", "y")]          # a+p is below chance, so not drawn
    assert VisualisationService.select_edges(g, focus_item="p") == []


def test_ring_order_keeps_linked_items_together():
    from basket_system.visualisation import VisualisationService
    edges = [("a", "z", 1.0), ("b", "y", 1.0), ("a", "m", 1.0)]
    order = VisualisationService.ring_order(["a", "b", "m", "y", "z"], edges)
    assert order == ["a", "m", "z", "b", "y"]           # a's links next to it, then the b-y pair
