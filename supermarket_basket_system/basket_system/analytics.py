"""Descriptive basket analytics built on repository SQL queries + pandas [R16]."""

from __future__ import annotations

import pandas as pd

from .repository import BasketRepository


class BasketAnalytics:
    def __init__(self, repository: BasketRepository) -> None:
        self.repo = repository

    def overview(self) -> pd.DataFrame:
        counts = self.repo.counts()
        sizes = self.repo.basket_sizes()["basket_size"]
        counts.update({
            "avg_items_per_basket": round(float(sizes.mean()), 2) if len(sizes) else 0,
            "median_items_per_basket": float(sizes.median()) if len(sizes) else 0,
            "largest_basket": int(sizes.max()) if len(sizes) else 0,
        })
        return pd.DataFrame(list(counts.items()), columns=["metric", "value"])

    def most_frequent_items(self, n: int = 10) -> pd.DataFrame:
        return self.repo.item_frequencies(ascending=False, limit=n)

    def least_frequent_items(self, n: int = 10) -> pd.DataFrame:
        return self.repo.item_frequencies(ascending=True, limit=n)

    def most_active_members(self, n: int = 10) -> pd.DataFrame:
        return self.repo.member_activity(limit=n)

    def purchases_per_member(self) -> pd.DataFrame:
        return self.repo.member_activity()

    def activity(self, period: str = "month") -> pd.DataFrame:
        return self.repo.activity_over_time(period)

    def basket_size_distribution(self) -> pd.DataFrame:
        sizes = self.repo.basket_sizes()
        dist = sizes["basket_size"].value_counts().sort_index()
        return dist.rename_axis("basket_size").reset_index(name="baskets")

    def repeat_purchase_rate(self, n: int = 10, min_buyers: int = 5) -> pd.DataFrame:
        """Items most often re-bought by the same member on different dates."""
        return self.repo.run_select(
            """WITH per_member AS (
                   SELECT i.item_name, t.member_id, COUNT(*) AS times
                   FROM basket_items bi
                   JOIN transactions t ON t.transaction_id = bi.transaction_id
                   JOIN items i ON i.item_id = bi.item_id
                   GROUP BY i.item_id, t.member_id)
               SELECT item_name,
                      COUNT(*)                                   AS buyers,
                      SUM(CASE WHEN times > 1 THEN 1 ELSE 0 END) AS repeat_buyers,
                      ROUND(1.0 * SUM(CASE WHEN times > 1 THEN 1 ELSE 0 END) / COUNT(*), 3) AS repeat_rate
               FROM per_member GROUP BY item_name
               HAVING buyers >= ?
               ORDER BY repeat_rate DESC, buyers DESC, item_name LIMIT ?""", (min_buyers, n))
