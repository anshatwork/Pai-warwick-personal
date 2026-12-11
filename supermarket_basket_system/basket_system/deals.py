"""Deals that help shoppers and the shop (docs/ROLES_LOGIN_DEALS.md section 4).

The data has no prices or margins (the brief puts money out of scope), so a
deal is a percentage off and its value is estimated in *baskets*, using the
support / confidence / lift measures already on the co-occurrence graph [R24][R26].

Definitions for a bundle "buy A, get B at d% off":
  n_A            baskets containing A
  w_AB           baskets containing both A and B (edge weight)
  confidence     w_AB / n_A: share of A-baskets that already contain B
  lift           confidence / (n_B / N): how much more often than chance
  reach          n_A - w_AB: A-baskets *without* B, the chances of an extra sale
  extra_sales    reach * confidence: extra B sales if the deal converts at the
                 rate shoppers already show (an estimate, not a forecast)

Discount size. Paying people for what they already do costs the shop and
changes nothing, so the discount falls as confidence rises; a strong link
(lift) makes a nudge more likely to work, so it rises with lift:

    discount = clamp(round5(max_discount * (1 - confidence) * min(lift, 2) / 2), 5, max_discount)

Ranking uses the bounded heap (TopKHeap.top_k, which returns (label, score)) like every other top-k in the system.
Complexity: bundle suggestions O(E log k) over E graph edges (each edge gives
two directions); slow movers O(V log V + E); win-back O(M) over members after
one SQL query; personalising for one member O(D log k) over D live deals.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from .data_cleaner import DataCleaner
from .repository import BasketRepository, RecordNotFoundError
from .structures import ItemCooccurrenceGraph
from .structures.top_k_heap import TopKHeap

KINDS = ("bundle", "slow_mover", "winback")


def prepare_deal(kind: str, target_item: str, discount_pct: int, known_items: set[str],
                 trigger_item: str | None = None, title: str | None = None,
                 est_reach: int = 0, est_extra_sales: float = 0.0) -> dict:
    """Check and normalise a deal before it is stored (shared by the API and the CLI)."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    if not 1 <= int(discount_pct) <= 90:
        raise ValueError("Discount must be from 1 to 90 percent")
    target, trigger = DataCleaner.normalise_item(target_item), DataCleaner.normalise_item(trigger_item) or None
    for name in (target, trigger):
        if name is not None and name not in known_items:
            raise RecordNotFoundError(f"Unknown item '{name}'")
    if kind != "winback" and trigger is None:
        raise ValueError("A bundle or slow-mover deal needs a trigger item")
    if not title:
        title = f"Buy {trigger}, get {discount_pct}% off {target}" if trigger else f"{discount_pct}% off {target}"
    return {"kind": kind, "trigger_item": trigger, "target_item": target, "discount_pct": int(discount_pct),
            "title": title, "est_reach": int(est_reach), "est_extra_sales": float(est_extra_sales)}


def discount_for(confidence: float, lift: float, max_discount: int = 25) -> int:
    raw = max_discount * (1 - confidence) * min(lift, 2.0) / 2
    return int(max(5, min(max_discount, 5 * round(raw / 5))))


class DealEngine:
    def __init__(self, graph: ItemCooccurrenceGraph, repo: BasketRepository, max_discount: int = 25) -> None:
        self.g = graph
        self.repo = repo
        self.max_discount = max_discount

    # ---- shop-wide suggestions (manager) --------------------------------------
    def _bundle(self, a: str, b: str, kind: str = "bundle", discount: int | None = None) -> dict:
        g = self.g
        conf, lift, w = g.confidence(a, b), g.lift(a, b), g.weight(a, b)
        reach = g.item_baskets(a) - w
        pct = discount if discount is not None else discount_for(conf, lift, self.max_discount)
        title = (f"Buy {a}, get {pct}% off {b}" if kind == "bundle"
                 else f"{pct}% off {b} when you buy {a}")
        return {"kind": kind, "trigger_item": a, "target_item": b, "discount_pct": pct, "title": title,
                "co_baskets": w, "confidence": round(conf, 4), "lift": round(lift, 3), "est_reach": reach,
                "est_extra_sales": round(reach * conf, 1),
                "why": f"{conf:.0%} of {a} baskets already have {b} (lift {lift:.2f}); "
                       f"{reach} {a} baskets did not."}

    def bundle_suggestions(self, k: int = 10, min_co_baskets: int = 10, min_lift: float = 1.1) -> list[dict]:
        """Best 'buy A, get B off' deals by estimated extra sales of B."""
        def candidates():
            for x, y, w in self.g.edges(min_co_baskets):
                for a, b in ((x, y), (y, x)):  # both directions: "buy x, b off y" and the reverse
                    if self.g.lift(a, b) >= min_lift:
                        reach = self.g.item_baskets(a) - w
                        yield reach * self.g.confidence(a, b), f"{a}\t{b}"
        return [self._bundle(*key.split("\t")) for key, _ in TopKHeap.top_k(candidates(), k)]

    def slow_mover_suggestions(self, k: int = 10, share: float = 0.25, min_co_baskets: int = 3) -> list[dict]:
        """Rarely bought items (bottom ``share`` by basket count), each paired
        with its strongest-lift popular partner. Full discount: the aim is to
        move stock that sells slowly."""
        items = sorted(self.g.items(), key=lambda i: (self.g.item_baskets(i), i))
        slow = items[:max(1, int(len(items) * share))]
        popular = set(items[len(items) // 2:])

        def candidates():
            for item in slow:
                partners = [(self.g.lift(p, item), p) for p, w in self.g.neighbours(item).items()
                            if p in popular and w >= min_co_baskets and self.g.lift(p, item) > 1]
                if partners:
                    _, partner = max(partners)
                    reach = self.g.item_baskets(partner) - self.g.weight(partner, item)
                    yield reach * self.g.confidence(partner, item), f"{partner}\t{item}"
        return [self._bundle(*key.split("\t"), kind="slow_mover", discount=self.max_discount)
                for key, _ in TopKHeap.top_k(candidates(), k)]

    def winback_suggestions(self, k: int = 10, lapsed_days: int = 180) -> list[dict]:
        """Items that are the favourite of the most lapsed members (last basket
        more than ``lapsed_days`` before the latest date in the data)."""
        latest = self.repo.latest_purchase_date()
        if latest is None:
            return []
        cutoff = (date.fromisoformat(latest) - timedelta(days=lapsed_days)).isoformat()
        lapsed = self.repo.lapsed_members(cutoff)
        counts = Counter(lapsed["favourite"])
        pct = self.max_discount
        return [{"kind": "winback", "trigger_item": None, "target_item": item, "discount_pct": pct,
                 "title": f"We miss you: {pct}% off {item}", "co_baskets": 0, "confidence": 0.0, "lift": 0.0,
                 "est_reach": int(n), "est_extra_sales": 0.0,
                 "why": f"Favourite item of {n} members with no basket since before {cutoff}."}
                for item, n in TopKHeap.top_k(((n, i) for i, n in counts.items()), k)]

    def suggestions(self, kind: str = "bundle", k: int = 10) -> list[dict]:
        return {"bundle": self.bundle_suggestions, "slow_mover": self.slow_mover_suggestions,
                "winback": self.winback_suggestions}[kind](k=k)

    # ---- one member (customer) --------------------------------------------------
    def for_member(self, member_id: int, live_deals: list[dict], k: int = 5, lapsed_days: int = 180) -> list[dict]:
        """Rank live deals for one member.

        relevance = P(member buys the trigger)            share of their baskets with it
                  + 0.5 * P(member buys the target)       they already buy it: a saving
                  + 0.3 if the graph recommends target    new to them: a sale for the shop
        Win-back deals count only for lapsed members, on items they have bought.
        With no history, deals are ranked by reach so a new member sees popular ones.
        """
        n, history = self.repo.member_item_counts(member_id)
        known = [d for d in live_deals if d["target_item"] in self.g
                 and (d["trigger_item"] is None or d["trigger_item"] in self.g)]
        if n == 0:
            top = TopKHeap.top_k(((d["est_reach"], -d["deal_id"]) for d in known
                                  if d["kind"] != "winback"), k)
            by_id = {d["deal_id"]: d for d in known}
            return [{**by_id[-i], "relevance": 0.0, "reason": "Popular with other shoppers"} for i, _ in top]

        favourites = sorted(history, key=lambda i: (-history[i], i))[:5]
        recommended = {r.item for r in self.g.recommend(favourites, 10)}
        latest = self.repo.latest_purchase_date()
        mine = self.repo.lapsed_members((date.fromisoformat(latest) - timedelta(days=lapsed_days)).isoformat())
        lapsed = int(member_id) in set(mine["member_id"])

        scored = []
        for d in known:
            target, trigger = d["target_item"], d["trigger_item"]
            if d["kind"] == "winback":
                if not (lapsed and target in history):
                    continue
                score, reason = 1.0 + history[target] / n, f"You used to buy {target}"
            else:
                p_trigger, p_target = history.get(trigger, 0) / n, history.get(target, 0) / n
                score = p_trigger + 0.5 * p_target + (0.3 if target in recommended else 0.0)
                if score == 0:
                    continue
                if p_target and p_trigger:
                    reason = f"You often buy both {trigger} and {target}: this saves you money"
                elif p_trigger:
                    reason = f"You buy {trigger}; shoppers like you also pick up {target}"
                elif target in recommended:
                    reason = "Picked for you from what you usually buy"
                else:
                    reason = f"You buy {target}"
            scored.append((round(score, 4), -d["deal_id"], reason))
        reasons = {i: r for _, i, r in scored}
        by_id = {d["deal_id"]: d for d in known}
        return [{**by_id[-i], "relevance": s, "reason": reasons[i]}
                for i, s in TopKHeap.top_k(((s, i) for s, i, _ in scored), k)]
