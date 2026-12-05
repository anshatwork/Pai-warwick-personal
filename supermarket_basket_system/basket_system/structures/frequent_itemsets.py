"""Frequent itemset mining with the Apriori principle (Agrawal & Srikant, 1994 [R25]).

The Apriori property: *every subset of a frequent itemset is also frequent*.
So a 3-item bundle can only be frequent if all three of its pairs are, and we
never count candidates that have an infrequent subset. This prunes the search
space level by level (1-itemsets -> 2-itemsets -> 3-itemsets ...).

This version generates candidates while scanning each basket (rather than the
paper's separate join step) because baskets here are small (avg ~2-3 items).
Only plain dicts, sets, tuples and itertools.combinations are used [R28], so it
stays within core data structures and needs no machine-learning library.

Complexity per level k: O(N * C(b', k) * k) where b' is the number of
*frequent* items in a basket; pruning keeps b' small in practice.
"""

from __future__ import annotations

from collections.abc import Iterable
from itertools import combinations

Itemset = tuple[str, ...]


def apriori_frequent_itemsets(baskets: Iterable[Iterable[str]], min_support_count: int = 2,
                              max_size: int = 3) -> dict[int, dict[Itemset, int]]:
    """Return {size: {itemset (sorted tuple): number of baskets containing it}}."""
    if min_support_count < 1:
        raise ValueError("min_support_count must be >= 1")
    basket_sets = [frozenset(b) for b in baskets]
    basket_sets = [b for b in basket_sets if b]

    # Level 1: count single items.
    counts: dict[Itemset, int] = {}
    for basket in basket_sets:
        for item in basket:
            key = (item,)
            counts[key] = counts.get(key, 0) + 1
    levels: dict[int, dict[Itemset, int]] = {
        1: {s: c for s, c in counts.items() if c >= min_support_count}}

    for size in range(2, max_size + 1):
        previous = levels[size - 1]
        if not previous:
            break
        frequent_items = {i for itemset in previous for i in itemset}
        counts = {}
        for basket in basket_sets:
            relevant = sorted(i for i in basket if i in frequent_items)
            if len(relevant) < size:
                continue
            for candidate in combinations(relevant, size):
                # Apriori pruning: all (size-1)-subsets must already be frequent.
                if all(sub in previous for sub in combinations(candidate, size - 1)):
                    counts[candidate] = counts.get(candidate, 0) + 1
        level = {s: c for s, c in counts.items() if c >= min_support_count}
        if not level:
            break
        levels[size] = level
    return levels
