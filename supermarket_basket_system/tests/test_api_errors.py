import logging

from fastapi.testclient import TestClient

from api.auth import current_user
from api.dependencies import get_repository
from api.main import create_app

from .conftest import client_for, make_config


def error_of(response):
    return response.json()["error"]


def test_not_found_uses_the_common_shape(client):
    response = client.get("/api/baskets/9999")
    body = error_of(response)
    assert response.status_code == 404
    assert body["status"] == 404 and "9999" in body["message"] and body["fields"] == []
    assert body["request_id"] == response.headers["x-request-id"]


def test_conflict_and_validation_errors(client):
    assert error_of(client.patch("/api/items/milk", json={"new_name": "bread"}))["status"] == 409
    body = error_of(client.get("/api/items", params={"limit": 0, "order": "random"}))
    assert body["status"] == 422
    fields = {f["field"] for f in body["fields"]}
    assert fields == {"query.limit", "query.order"}
    assert all(f["message"] for f in body["fields"])


def test_manual_422_and_bad_json_body(client):
    assert error_of(client.get("/api/records", params={"start": "2015-02-01", "end": "2015-01-01"}))["status"] == 422
    body = error_of(client.post("/api/baskets/items", json={"member_id": 0, "item": "tea"}))
    assert {"body.member_id", "body.purchase_date"} <= {f["field"] for f in body["fields"]}


def test_unknown_route_and_wrong_method(client):
    assert error_of(client.get("/api/nope"))["status"] == 404
    wrong = client.delete("/api/summary")
    assert error_of(wrong)["status"] == 405 and "allow" in wrong.headers


def test_unexpected_error_hides_internals_but_logs_them(tmp_path, caplog):
    app = create_app()

    def broken():
        raise RuntimeError("secret database path /srv/private.db")

    app.dependency_overrides[get_repository] = broken
    app.dependency_overrides[current_user] = lambda: {"user_id": 1, "role": "manager"}  # skip sign-in
    client = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="basket_api"):
        response = client.get("/api/summary")
    body = error_of(response)
    assert response.status_code == 500 and body["message"] == "Internal server error"
    assert "secret" not in response.text
    assert body["request_id"] in caplog.text and "secret database path" in caplog.text
    assert response.headers["x-request-id"] == body["request_id"]


def test_request_id_is_reused_when_safe_and_replaced_when_not(client):
    assert client.get("/api/health", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"] == "abc-123"
    hostile = client.get("/api/health", headers={"X-Request-ID": "x y\tz"})
    assert hostile.headers["x-request-id"] != "x y\tz" and len(hostile.headers["x-request-id"]) == 12


def test_each_request_is_logged_without_the_query_string(client, caplog):
    with caplog.at_level(logging.INFO, logger="basket_api"):
        client.get("/api/records", params={"item": "private search text"})
    line = next(r.getMessage() for r in caplog.records if "/api/records" in r.getMessage())
    assert "GET /api/records -> 200" in line and "private" not in line


def test_success_responses_are_unchanged(tmp_path):
    assert client_for(make_config(tmp_path)).get("/api/summary").json()["baskets"] == 0
