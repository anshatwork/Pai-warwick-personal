"""Deal engine on the tiny dataset (conftest.py). N = 4 baskets:
  B1 member 1, 2015-01-01: bread, butter, milk    B2 member 2, 2015-01-01: bread, butter
  B3 member 1, 2015-01-02: bread, butter, jam     B4 member 3, 2015-02-15: milk
Worked by hand: bread -> jam has confidence 1/3, lift (1/3)/(1/4) = 1.333,
reach 3 - 1 = 2 bread baskets without jam, extra sales 2 * 1/3 = 0.67.
bread -> butter has confidence 1, so reach 0: nothing to gain from a deal.
"""

import pytest

from api.dependencies import get_config
from basket_system.deals import DealEngine, discount_for
from tests.conftest import client_for, sign_in_as


def test_discount_falls_with_confidence_and_rises_with_lift():
    assert discount_for(0.0, 2.0) == 25           # strong link nobody acts on yet: full nudge
    assert discount_for(0.9, 2.0) == 5            # they already buy it: minimum
    assert discount_for(0.3, 1.0) < discount_for(0.3, 1.8)
    assert discount_for(1 / 3, 4 / 3) == 10       # 25 * 2/3 * 0.667 = 11.1 -> nearest 5


@pytest.fixture
def engine(app):
    return DealEngine(app.algorithms.graph, app.repo)


def test_bundle_suggestions_rank_by_extra_sales(engine):
    deals = engine.bundle_suggestions(k=2, min_co_baskets=1)
    assert [(d["trigger_item"], d["target_item"]) for d in deals] == [("bread", "jam"), ("butter", "jam")]
    top = deals[0]
    assert (top["confidence"], top["lift"], top["est_reach"], top["est_extra_sales"]) == (0.3333, 1.333, 2, 0.7)
    assert top["discount_pct"] == 10 and top["title"] == "Buy bread, get 10% off jam"


def test_pairs_below_min_lift_are_never_suggested(engine):
    pairs = {(d["trigger_item"], d["target_item"]) for d in engine.bundle_suggestions(k=50, min_co_baskets=1)}
    assert ("bread", "milk") not in pairs           # lift 0.667: bought together less than chance


def test_winback_targets_lapsed_members_favourite(engine):
    deals = engine.winback_suggestions(k=5, lapsed_days=30)   # latest 2015-02-15, cut-off 2015-01-16
    assert [(d["target_item"], d["est_reach"]) for d in deals] == [("bread", 2)]   # members 1 and 2


def live(deal_id, kind, trigger, target, reach=0):
    return {"deal_id": deal_id, "kind": kind, "trigger_item": trigger, "target_item": target, "discount_pct": 10,
            "title": "t", "status": "active", "est_reach": reach, "est_extra_sales": 0.0, "created_by": None,
            "created_at": "2026-01-01T00:00:00"}


def test_member_deals_are_personal(engine):
    deals = [live(1, "bundle", "bread", "jam"), live(2, "bundle", "milk", "bread"), live(3, "winback", None, "milk")]
    mine = engine.for_member(1, deals, lapsed_days=30)                # member 1 is lapsed (last 2015-01-02)
    assert [(d["deal_id"], d["relevance"]) for d in mine] == [
        (3, 1.5),     # win-back: 1 + milk in 1 of 2 baskets
        (1, 1.25),    # bread in 2/2 baskets + 0.5 * jam in 1/2
        (2, 1.0)]     # milk 1/2 + 0.5 * bread 2/2
    assert "both bread and jam" in mine[1]["reason"]
    member3 = engine.for_member(3, deals, lapsed_days=30)              # milk only, not lapsed
    assert [d["deal_id"] for d in member3] == [2]


def test_member_with_no_history_sees_widest_reach(engine):
    deals = [live(1, "bundle", "bread", "jam", reach=2), live(2, "bundle", "butter", "milk", reach=5),
             live(3, "winback", None, "bread", reach=9)]
    assert [d["deal_id"] for d in engine.for_member(99, deals)] == [2, 1]   # win-back never for strangers


def test_deals_for_items_that_no_longer_exist_are_hidden(engine):
    assert engine.for_member(1, [live(1, "bundle", "bread", "caviar")]) == []


# ---- API --------------------------------------------------------------------------
def test_publish_list_end_and_permissions(client):
    config = client.app.dependency_overrides[get_config]()
    staff = client_for(config, role="staff")
    assert staff.get("/api/deals/suggestions").status_code == 403
    assert client.get("/api/deals/suggestions", params={"kind": "winback"}).status_code == 200

    new = {"kind": "bundle", "trigger_item": "Bread", "target_item": "jam", "discount_pct": 10}
    assert staff.post("/api/deals", json=new).status_code == 403
    made = client.post("/api/deals", json=new)
    assert made.status_code == 201 and made.json()["title"] == "Buy bread, get 10% off jam"
    assert client.post("/api/deals", json=new).status_code == 409             # already live
    assert [d["deal_id"] for d in staff.get("/api/deals").json()] == [made.json()["deal_id"]]

    ended = client.patch(f"/api/deals/{made.json()['deal_id']}", json={"status": "ended"}).json()
    assert ended["status"] == "ended" and staff.get("/api/deals").json() == []
    assert client.post("/api/deals", json=new).status_code == 201             # can run it again
    assert client.post("/api/deals", json={**new, "target_item": "caviar"}).status_code == 404
    assert client.post("/api/deals", json={**new, "trigger_item": None}).status_code == 422
    assert client.get("/api/audit").json()[0]["action"] == "PUBLISH_DEAL"


def test_customer_sees_only_their_own_data(client):
    config = client.app.dependency_overrides[get_config]()
    client.post("/api/deals", json={"kind": "bundle", "trigger_item": "bread", "target_item": "jam",
                                    "discount_pct": 10})
    client.post("/api/users", json={"email": "m2@shop.test", "role": "customer", "member_id": 2})
    token = sign_in_as(config, "m2@shop.test", "customer")
    me = client_for(config, role=None)
    me.headers["Authorization"] = f"Bearer {token}"
    deals = me.get("/api/me/deals").json()
    assert deals[0]["target_item"] == "jam" and deals[0]["reason"].startswith("You buy bread")
    assert {line["member_id"] for line in me.get("/api/me/baskets").json()} == {2}
    assert me.get("/api/me/profile").json()["baskets"] == 1
    assert me.get("/api/deals").status_code == 403 and me.get("/api/records").status_code == 403
    assert client.get("/api/me/deals").status_code == 404     # the manager has no member number
