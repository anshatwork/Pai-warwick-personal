"""Repairing malformed data (manager tools, docs/ROLES_LOGIN_DEALS.md section 3).

* Rejected CSV rows: the manager re-enters the values as typed fields (a
  member number >= 1, an ISO date, a non-blank item name), validated by the API
  schema and by the same repository method a normal edit uses, so a "fix"
  cannot sneak a bad row past the rules. Re-parsing free text was rejected:
  day-first parsing would read an ISO date such as 2015-03-01 as 3 January.
* Near-duplicate item names ("yoghurt" / "yogurt"): found by comparing every
  pair of names with the standard library's difflib ratio, which
  is 2*M / T for M matching characters out of T in both strings.
  Time O(n^2 * L^2) for n names of length L; with n = 167 items that is about
  14,000 comparisons of short strings, well under a second. Space O(n).
"""

from __future__ import annotations

from datetime import UTC, datetime
from difflib import SequenceMatcher
from itertools import combinations

from .repository import BasketRepository, RecordConflictError


class DataFixService:
    def __init__(self, repo: BasketRepository) -> None:
        self.repo = repo

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")

    # ---- rejected rows ------------------------------------------------------
    def fix_rejected(self, row_id: int, member_id: int, purchase_date: str, item: str, quantity: int = 1,
                     by: int | None = None) -> int:
        """Add the corrected line and mark the row fixed. Returns the basket id."""
        if self.repo.get_rejected(row_id)["status"] != "open":
            raise RecordConflictError(f"Rejected row {row_id} is already resolved")
        if member_id < 1:
            raise ValueError("Member number must be at least 1")
        tx = self.repo.add_basket_item(member_id, purchase_date, item, quantity)
        self.repo.resolve_rejected(row_id, "fixed", self._now(), by, tx)
        return tx

    def discard_rejected(self, row_id: int, by: int | None = None) -> None:
        self.repo.resolve_rejected(row_id, "discarded", self._now(), by)

    # ---- near-duplicate item names -------------------------------------------
    def similar_items(self, min_ratio: float = 0.85, limit: int = 50) -> list[dict]:
        """Pairs of item names that look like the same product, most similar first.
        `suggested_target` is the name used in more baskets."""
        usage = self.repo.item_usage()
        pairs = []
        for a, b in combinations(sorted(usage), 2):
            ratio = SequenceMatcher(None, a, b).ratio()
            if ratio >= min_ratio:
                target = a if usage[a] >= usage[b] else b
                pairs.append({"item_a": a, "item_b": b, "similarity": round(ratio, 3),
                              "baskets_a": usage[a], "baskets_b": usage[b], "suggested_target": target})
        pairs.sort(key=lambda p: (-p["similarity"], p["item_a"]))
        return pairs[:limit]
