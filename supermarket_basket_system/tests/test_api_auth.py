"""Sign-in routes and who may call what."""

import re

from api.dependencies import get_config
from api.routers.auth import get_google_verifier
from tests.conftest import client_for, make_config, sign_in_as


def code_in(client) -> str:
    return re.search(r"\b(\d{6})\b", client.outbox.sent[-1][2]).group(1)


def make_config_from(client):
    return client.app.dependency_overrides[get_config]()


def test_dashboards_need_sign_in(client):
    anon = client_for(make_config_from(client), role=None)
    response = anon.get("/api/summary")
    assert response.status_code == 401 and response.headers["www-authenticate"] == "Bearer"
    assert anon.get("/api/health").status_code == 200
    bad = anon.get("/api/summary", headers={"Authorization": "Bearer not-a-real-token"})
    assert bad.status_code == 401


def test_email_code_flow_and_logout(tmp_path):
    client = client_for(make_config(tmp_path), role=None)
    assert client.post("/api/auth/otp/request", json={"email": "shopper@mail.test"}).status_code == 202
    assert client.post("/api/auth/otp/request", json={"email": "shopper@mail.test"}).status_code == 429
    wrong_code = f"{(int(code_in(client)) + 1) % 10**6:06d}"
    wrong = client.post("/api/auth/otp/verify", json={"email": "shopper@mail.test", "code": wrong_code})
    assert wrong.status_code == 401
    code = code_in(client)
    no_account = client.post("/api/auth/otp/verify", json={"email": "shopper@mail.test", "code": code})
    assert no_account.status_code == 404 and "Sign up" in no_account.json()["error"]["message"]
    session = client.post("/api/auth/otp/verify",
                          json={"email": "shopper@mail.test", "code": code, "mode": "signup"}).json()
    headers = {"Authorization": f"Bearer {session['token']}"}
    assert client.get("/api/auth/me", headers=headers).json()["role"] == "customer"
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_code_request_validates_email(tmp_path):
    client = client_for(make_config(tmp_path), role=None)
    assert client.post("/api/auth/otp/request", json={"email": "not an email"}).status_code == 422
    assert client.post("/api/auth/otp/verify", json={"email": "a@b.test", "code": "12ab56"}).status_code == 422


def test_role_rules(client):
    config = make_config_from(client)
    customer = client_for(config, role="customer")
    staff = client_for(config, role="staff")
    assert customer.get("/api/summary").status_code == 403
    assert staff.get("/api/summary").status_code == 200
    new = {"member_id": 9, "purchase_date": "2015-03-01", "item": "tea"}
    assert customer.post("/api/baskets/items", json=new).status_code == 403
    tx = staff.post("/api/baskets/items", json=new).json()[0]["transaction_id"]   # staff record sales
    assert staff.delete(f"/api/baskets/{tx}").status_code == 403                  # but cannot fix data
    assert staff.post("/api/import?confirm=true").status_code == 403
    assert staff.get("/api/users").status_code == 403
    assert client.delete(f"/api/baskets/{tx}").status_code == 204                 # manager can


def test_manager_adds_and_disables_staff_and_edits_are_audited(client):
    added = client.post("/api/users", json={"email": "Till@Shop.test", "role": "staff"})
    assert added.status_code == 201 and added.json()["email"] == "till@shop.test"
    assert client.post("/api/users", json={"email": "till@shop.test"}).status_code == 409
    staff_id = added.json()["user_id"]
    token = sign_in_as(make_config_from(client), "till@shop.test", "staff")
    as_staff = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/summary", headers=as_staff).status_code == 200
    assert client.patch(f"/api/users/{staff_id}", json={"active": False}).json()["active"] is False
    assert client.get("/api/summary", headers=as_staff).status_code == 401

    client.patch("/api/items/jam", json={"new_name": "strawberry jam"})
    actions = [e["action"] for e in client.get("/api/audit").json()]
    assert actions[0] == "RENAME_ITEM" and "UPDATE_USER" in actions and "ADD_USER" in actions


def test_staff_list_filters_by_role(client):
    client.post("/api/users", json={"email": "s1@shop.test", "role": "staff"})
    roles = {u["role"] for u in client.get("/api/users", params={"role": "staff"}).json()}
    assert roles == {"staff"}


def test_google_route(tmp_path, monkeypatch):
    client = client_for(make_config(tmp_path), role=None)
    assert client.post("/api/auth/google", json={"id_token": "x" * 20}).status_code == 404  # not configured
    monkeypatch.setenv("BASKET_GOOGLE_CLIENT_ID", "cid")
    assert client.get("/api/auth/config").json() == {"email_code": True, "google_client_id": "cid", "mock_login": False}
    client.app.dependency_overrides[get_google_verifier] = lambda: (
        lambda token, cid: {"email": "g@mail.test", "email_verified": "true", "name": "G"})
    assert client.post("/api/auth/google", json={"id_token": "x" * 20}).status_code == 404   # no account yet
    body = client.post("/api/auth/google", json={"id_token": "x" * 20, "mode": "signup"}).json()
    assert body["user"]["email"] == "g@mail.test" and body["user"]["display_name"] == "G"


def test_choose_member_route(client):
    config = client.app.dependency_overrides[get_config]()
    shopper = client_for(config, role=None)
    shopper.post("/api/auth/otp/request", json={"email": "s@mail.test"})
    session = shopper.post("/api/auth/otp/verify",
                           json={"email": "s@mail.test", "code": code_in(shopper), "mode": "signup"}).json()
    shopper.headers["Authorization"] = f"Bearer {session['token']}"
    assert shopper.get("/api/me/deals").status_code == 404                   # no member yet
    assert shopper.post("/api/auth/member", json={"member_id": 999}).status_code == 404
    assert shopper.post("/api/auth/member", json={"member_id": 1}).json()["member_id"] == 1
    assert shopper.post("/api/auth/member", json={}).status_code == 409      # already chosen
    assert shopper.get("/api/me/profile").json()["baskets"] == 2
    assert client.post("/api/auth/member", json={}).status_code == 409       # managers have none



def test_mock_sign_in_is_off_unless_enabled(client, monkeypatch):
    anon = client_for(client.app.dependency_overrides[get_config](), role=None)
    assert anon.post("/api/auth/mock", json={"role": "manager"}).status_code == 404
    monkeypatch.setenv("BASKET_MOCK_LOGIN", "1")
    assert anon.get("/api/auth/config").json()["mock_login"] is True
    manager = anon.post("/api/auth/mock", json={"role": "manager"}).json()
    assert manager["user"]["role"] == "manager"
    assert anon.get("/api/users", headers={"Authorization": f"Bearer {manager['token']}"}).status_code == 200
    member = anon.post("/api/auth/mock", json={"role": "customer", "member_id": 2}).json()
    assert member["user"]["member_id"] == 2
    assert anon.post("/api/auth/mock", json={"role": "customer", "member_id": 999}).status_code == 404
    assert anon.post("/api/auth/mock", json={"role": "customer"}).status_code == 422
    assert anon.post("/api/auth/mock", json={"role": "admin"}).status_code == 422


def test_demo_member_list(client, monkeypatch):
    anon = client_for(client.app.dependency_overrides[get_config](), role=None)
    assert anon.get("/api/auth/members").status_code == 404                  # off unless BASKET_MOCK_LOGIN=1
    monkeypatch.setenv("BASKET_MOCK_LOGIN", "1")
    everyone = anon.get("/api/auth/members").json()
    # Tiny data: member 1 has 2 baskets, member 2 has 1, member 3 has 1.
    rows = [(m["member_id"], m["baskets"], m["taken"]) for m in everyone]
    assert rows == [(1, 2, False), (2, 1, False), (3, 1, False)]
    assert [m["member_id"] for m in anon.get("/api/auth/members", params={"q": "2"}).json()] == [2]
    assert anon.get("/api/auth/members", params={"q": "abc"}).status_code == 422
    assert len(anon.get("/api/auth/members", params={"limit": 2}).json()) == 2
    # A real account on member 2 makes it taken (placeholders do not count).
    client.post("/api/users", json={"email": "real@mail.test", "role": "customer", "member_id": 2})
    client.post("/api/users", json={"email": "member3@example.com", "role": "customer", "member_id": 3})
    taken = {m["member_id"]: m["taken"] for m in anon.get("/api/auth/members").json()}
    assert taken == {1: False, 2: True, 3: False}
    free = [m["member_id"] for m in anon.get("/api/auth/members", params={"free": "true"}).json()]
    assert free == [1, 3]


def test_member_route_replace(client):
    config = client.app.dependency_overrides[get_config]()
    me = client_for(config, role="customer")                 # sign_in_as gives the customer a member number
    assert me.post("/api/auth/member", json={"member_id": 1}).status_code == 409          # without replace
    assert me.post("/api/auth/member", json={"member_id": 1, "replace": True}).json()["member_id"] == 1
