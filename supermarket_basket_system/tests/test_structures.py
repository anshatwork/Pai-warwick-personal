import pytest

from basket_system.structures import ItemCooccurrenceGraph, TopKHeap, apriori_frequent_itemsets
from basket_system.structures.frequent_itemsets import generate_candidates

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


def test_bfs_levels_do_not_depend_on_insertion_order():
    baskets = [{"a", "b"}, {"b", "c"}, {"a", "d"}, {"d", "c"}, {"c", "e"}]
    forward = ItemCooccurrenceGraph.from_baskets(baskets)
    backward = ItemCooccurrenceGraph.from_baskets(reversed(baskets))
    assert forward.bfs_related("a", 3) == backward.bfs_related("a", 3) == \
        [("b", 1), ("d", 1), ("c", 2), ("e", 3)]


def test_bfs_orders_a_level_by_strength_of_link_to_start():
    g = ItemCooccurrenceGraph.from_baskets([{"s", "weak"}, {"s", "strong"}, {"s", "strong"}])
    assert g.bfs_related("s", 1) == [("strong", 1), ("weak", 1)]


def test_density_and_above_chance_traversals(graph):
    assert graph.density == pytest.approx(5 / 6)       # 5 of the 6 possible pairs of 4 items
    # milk's two links have lift 2/3; above chance it is cut off from everything.
    assert graph.bfs_related("milk", 2, min_lift=1.0) == []
    assert graph.connected_components(min_lift=1.0) == [["bread", "butter", "jam"], ["milk"]]
    assert ItemCooccurrenceGraph().density == 0.0


def test_apriori_gen_joins_on_prefix_and_prunes():
    # Classic example: ab+ac -> abc (kept: bc is frequent); bc+bd -> bcd (pruned: cd is not).
    frequent_pairs = [("a", "b"), ("a", "c"), ("b", "c"), ("b", "d")]
    assert generate_candidates(frequent_pairs, 3) == [("a", "b", "c")]
    assert generate_candidates([("a",), ("b",), ("c",)], 2) == [("a", "b"), ("a", "c"), ("b", "c")]


@pytest.mark.parametrize("seed", range(5))
def test_apriori_matches_brute_force(seed):
    """Every itemset Apriori reports, and no other, appears in >= min_support baskets."""
    import random
    from collections import Counter
    from itertools import combinations
    rng = random.Random(seed)
    items = list("abcdefghij")
    # Mix small baskets with a few large ones so both counting strategies run.
    baskets = [set(rng.sample(items, rng.randint(1, 4))) for _ in range(120)]
    baskets += [set(rng.sample(items, 9)) for _ in range(5)]
    levels = apriori_frequent_itemsets(baskets, min_support_count=4, max_size=4)
    for size in range(1, 5):
        brute = Counter(c for b in baskets for c in combinations(sorted(b), size))
        expected = {s: n for s, n in brute.items() if n >= 4}
        assert levels.get(size, {}) == expected


def test_basket_index_intersects_and_recommends_exactly():
    from basket_system.structures import BasketIndex
    index = BasketIndex.from_baskets(dict(enumerate(BASKETS)))
    assert index.baskets_with_all(["bread", "butter"]) == {0, 1, 2}
    assert index.baskets_with_all(["milk", "jam"]) == set()
    # Of the 3 baskets with bread AND butter: jam in 1 (expected 3 * 1/4), milk in 1 (expected 3 * 2/4).
    (jam, milk) = index.recommend(["bread", "butter"], k=2)
    assert jam[:2] == ("jam", 1) and jam[2] == pytest.approx(1 / 3) and jam[4] == pytest.approx(0.25)
    assert milk[0] == "milk" and milk[3] == pytest.approx((1 / 3) / (2 / 4))
    assert index.recommend(["milk", "jam"]) == []


def test_exact_recommendation_differs_from_pairwise_average():
    """c is bought with a and with b, but never with both; d only ever with both."""
    from basket_system.structures import BasketIndex
    baskets = [{"a", "c"}] * 4 + [{"b", "c"}] * 4 + [{"a", "b", "d"}] * 2 + [{"e"}] * 4
    graph = ItemCooccurrenceGraph.from_baskets(baskets)
    assert graph.recommend(["a", "b"], k=1)[0].item == "c"        # pairwise average is misled
    assert BasketIndex.from_baskets(dict(enumerate(baskets))).recommend(["a", "b"], k=1)[0][0] == "d"


def test_exact_recommendation_honours_the_ranking():
    """With a and b together (4 baskets), x is in 3 of them but in 9 of 10 baskets overall;
    y is in 1 of them but in 1 of 10 overall. count/confidence pick x, lift/excess pick y.
    (Regression: the exact version once ignored `by`, so the API's ranking option did nothing.)"""
    from basket_system.structures import BasketIndex
    baskets = [{"a", "b", "x"}] * 3 + [{"a", "b", "y"}] + [{"x"}] * 6
    index = BasketIndex.from_baskets(dict(enumerate(baskets)))
    assert [index.recommend(["a", "b"], k=1, by=by)[0][0] for by in ("count", "confidence", "lift", "excess")] == [
        "x", "x", "y", "y"]
    x = index.recommend(["a", "b"], by="count")[0]
    assert x[3] == pytest.approx(0.75 / 0.9) and x[4] == pytest.approx(3 - 4 * 0.9)   # lift, excess
    with pytest.raises(ValueError):
        index.recommend(["a", "b"], by="popularity")
