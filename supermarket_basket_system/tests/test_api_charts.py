import pytest

from .conftest import client_for, make_config

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize("name", ["top-items", "active-members", "activity", "basket-sizes", "network"])
def test_every_chart_is_a_png(client, name):
    response = client.get(f"/api/charts/{name}.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(PNG_MAGIC)


def test_network_focus_and_unknown_focus(client):
    assert client.get("/api/charts/network.png", params={"focus": "BREAD"}).status_code == 200
    # an item that does not exist draws the "No edges" placeholder rather than failing
    assert client.get("/api/charts/network.png", params={"focus": "caviar"}).status_code == 200


def test_bad_chart_requests(client):
    assert client.get("/api/charts/pie.png").status_code == 422
    assert client.get("/api/charts/top-items.png", params={"limit": 0}).status_code == 422
    assert client.get("/api/charts/activity.png", params={"period": "week"}).status_code == 422


def test_chart_on_empty_database_is_409(tmp_path):
    assert client_for(make_config(tmp_path)).get("/api/charts/top-items.png").status_code == 409


def test_network_ranking_option(client):
    for by in ("excess", "lift", "count"):
        assert client.get("/api/charts/network.png", params={"by": by}).status_code == 200
    assert client.get("/api/charts/network.png", params={"by": "confidence"}).status_code == 422
