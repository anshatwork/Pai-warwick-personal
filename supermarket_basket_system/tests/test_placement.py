"""Layout zones. Hand-made baskets so every lift can be worked out by hand."""

import pytest

from basket_system.placement import DisjointSet, LayoutAdvisor
from basket_system.structures import ItemCooccurrenceGraph


def test_disjoint_set_union_find_and_sizes():
    s = DisjointSet()
    for x in "abcde":
        s.add(x)
    s.union("a", "b")
    s.union("c", "d")
    s.union("b", "d")
    assert s.find("a") == s.find("c") and s.size("d") == 4 and s.size("e") == 1
    assert sorted(map(sorted, s.groups().values())) == [["a", "b", "c", "d"], ["e"]]


# 10 baskets. tea+biscuits always together (4 baskets); jam+scones (3);
# milk is in 8 baskets with everything, so its lift with anything is about 1 or less.
BASKETS = ([{"tea", "biscuits", "milk"}] * 3 + [{"tea", "biscuits"}]
           + [{"jam", "scones", "milk"}] * 3 + [{"milk"}] * 2 + [{"bread"}])


@pytest.fixture
def advisor():
    return LayoutAdvisor(ItemCooccurrenceGraph.from_baskets(BASKETS))


def test_links_rank_by_lift_not_count(advisor):
    links = advisor.links(min_co_baskets=1, min_lift=1.0)
    # jam+scones: conf 1, P(scones) = 0.3 -> lift 3.333; tea+biscuits: lift 1/0.4 = 2.5;
    # jam+milk: conf(jam->milk) = 1, P(milk) = 0.8 -> lift 1.25 (weak but above 1).
    assert [(link.item_a, link.item_b, link.lift) for link in links] == [
        ("jam", "scones", 3.333), ("biscuits", "tea", 2.5), ("jam", "milk", 1.25), ("milk", "scones", 1.25)]
    # milk+tea: conf(tea->milk) = 3/4 -> lift 0.9375, below 1: not a link, despite 3 shared baskets.
    assert ("milk", "tea") not in {(link.item_a, link.item_b) for link in links}


def test_min_co_baskets_drops_thin_evidence(advisor):
    assert [(link.item_a, link.item_b) for link in advisor.links(min_co_baskets=4, min_lift=1.0)] == [
        ("biscuits", "tea")]


def test_zones_respect_the_size_cap():
    # a chain of strong links a-b, b-c, c-d (each pair in 2 baskets) plus filler baskets.
    baskets = [{"a", "b"}] * 2 + [{"b", "c"}] * 2 + [{"c", "d"}] * 2 + [{"x"}] * 6
    advisor = LayoutAdvisor(ItemCooccurrenceGraph.from_baskets(baskets))
    links = advisor.links(min_co_baskets=1, min_lift=1.0)
    assert [z["items"] for z in advisor.zones(links, max_zone_size=4)] == [["a", "b", "c", "d"]]
    capped = [z["items"] for z in advisor.zones(links, max_zone_size=2)]
    assert all(len(items) <= 2 for items in capped) and len(capped) == 2
    with pytest.raises(ValueError):
        advisor.zones(links, max_zone_size=1)


def test_report_and_anchors(advisor):
    report = advisor.report(min_co_baskets=1, min_lift=1.3, max_zone_size=6, k=5)  # 1.3 leaves out milk
    assert report["anchors"][0] == {"item": "milk", "baskets": 8, "share": 0.8}
    assert sorted(z["items"] for z in report["zones"]) == [["biscuits", "tea"], ["jam", "scones"]]
    assert report["items_in_zones"] == 4 and report["candidate_links"] == 2
    assert report["zones"][0]["reach_at_least"] >= 3


def test_layout_route_is_for_managers(client):
    from api.dependencies import get_config
    from tests.conftest import client_for
    body = client.get("/api/insights/layout", params={"min_co_baskets": 2, "min_lift": 1.0}).json()
    # Tiny dataset: bread+butter share 3 baskets, lift 1.333.
    assert body["pairs"][0] == {"item_a": "bread", "item_b": "butter", "co_baskets": 3, "lift": 1.333,
                                "confidence_a_to_b": 1.0, "confidence_b_to_a": 1.0}
    assert body["zones"][0]["items"] == ["bread", "butter"]
    assert client.get("/api/insights/layout", params={"max_zone_size": 1}).status_code == 422
    staff = client_for(client.app.dependency_overrides[get_config](), role="staff")
    assert staff.get("/api/insights/layout").status_code == 403
