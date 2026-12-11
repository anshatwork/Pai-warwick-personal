"""Frequent itemset mining with Apriori (Agrawal & Srikant, 1994 [R25]).

The Apriori property: *every subset of a frequent itemset is also frequent*.
So a 3-item bundle can only be frequent if all three of its pairs are, and we
never count candidates that have an infrequent subset. The search runs level
by level (1-itemsets -> 2-itemsets -> 3-itemsets ...); each level k > 1 has the
three steps of the paper's ``apriori-gen`` plus a counting pass:

  1. join:  two frequent (k-1)-itemsets that agree on their first k-2 items
            (items kept in sorted order) give one k-item candidate;
  2. prune: drop a candidate if any of its (k-1)-subsets is not frequent;
  3. count: one pass over the baskets counts how many contain each candidate;
  4. keep the candidates seen in at least ``min_support_count`` baskets.

Only plain dicts, sets, tuples and itertools.combinations are used [R28], so it
stays within core data structures and needs no machine-learning library.

Complexity, with N = baskets, L = |L_(k-1)| frequent (k-1)-itemsets,
C = |C_k| candidates after pruning, b' = frequent items in a basket:
  join   O(L^2 * k) in the worst case: only itemsets sharing a (k-2)-prefix are
         paired, and they sit next to each other once the list is sorted;
  prune  O(C * k * k): k subsets per candidate, each hashed in O(k);
  count  O(N * min(C(b', k), C) * k): for each basket the cheaper of
         (a) enumerating its k-subsets and looking each up in a dict, or
         (b) testing every candidate with a subset check.
Counting dominates. On this dataset b' is about 2.5, so C(b', 3) is tiny and
option (a) is used for nearly every basket.
"""

from __future__ import annotations

from collections.abc import Iterable
from itertools import combinations
from math import comb

Itemset = tuple[str, ...]


def generate_candidates(frequent: Iterable[Itemset], size: int) -> list[Itemset]:
    """apriori-gen: join frequent (size-1)-itemsets sharing a (size-2)-prefix,
    then prune any candidate with an infrequent (size-1)-subset. Itemsets
    must be sorted tuples; the result is sorted too."""
    previous = sorted(frequent)
    previous_set = set(previous)
    candidates: list[Itemset] = []
    for i, first in enumerate(previous):
        for second in previous[i + 1:]:
            if first[:-1] != second[:-1]:
                break  # sorted: no later itemset shares this prefix
            candidate = first + (second[-1],)
            # A candidate's two "parents" are frequent by construction; check the rest.
            if all(sub in previous_set for sub in combinations(candidate, size - 1)):
                candidates.append(candidate)
    return candidates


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
    frequent_items = {s[0] for s in levels[1]}

    for size in range(2, max_size + 1):
        candidates = generate_candidates(levels[size - 1], size)
        if not candidates:
            break
        counts = dict.fromkeys(candidates, 0)
        for basket in basket_sets:
            relevant = sorted(i for i in basket if i in frequent_items)
            if len(relevant) < size:
                continue
            if comb(len(relevant), size) <= len(candidates):
                for subset in combinations(relevant, size):      # (a) few subsets: look each up
                    if subset in counts:
                        counts[subset] += 1
            else:
                for candidate in candidates:                     # (b) few candidates: test each
                    if basket.issuperset(candidate):
                        counts[candidate] += 1
        level = {s: c for s, c in counts.items() if c >= min_support_count}
        if not level:
            break
        levels[size] = level
    return levels
