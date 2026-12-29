"""Signing up, signing in, and who owns what."""

from datetime import UTC, datetime, timedelta

import pytest
from conftest import ACCOUNT
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from botguard.accounts import set_password
from botguard.api.deps import COOKIE
from botguard.config import get_settings
from botguard.models import DEFAULT_AGENCY_ID, Agency, Base, User, UserSession

SIGN_IN = {name: ACCOUNT[name] for name in ("email", "password")}


def second_account(client) -> TestClient:
    other = TestClient(client.app)
    response = other.post("/account", json={**ACCOUNT, "email": "second@agency.example"})
    assert response.status_code == 201
    return other


def test_every_route_needs_an_account_except_these(visitor) -> None:
    public = set()
    for path, methods in visitor.app.openapi()["paths"].items():
        for method in methods:
            url = path
            for name in ("bot_id", "document_id", "question_id", "run_id", "result_id"):
                url = url.replace(f"{{{name}}}", str(DEFAULT_AGENCY_ID))
            if visitor.request(method, url).status_code != 401:
                public.add((method.upper(), path))
    assert public == {
        ("GET", "/health"),
        ("GET", "/meta"),
        ("POST", "/account"),
        ("POST", "/session"),
        ("DELETE", "/session"),
    }


def test_the_first_account_takes_over_what_was_there(visitor, sample) -> None:
    assert visitor.get("/meta").json()["has_accounts"] is False
    account = visitor.post("/account", json={**ACCOUNT, "email": " Owner@Agency.example "}).json()
    assert account == {
        "email": "owner@agency.example",
        "agency_name": "First agency",
        "timezone": "Asia/Dhaka",
        "wants_alerts": True,
    }
    assert [bot["id"] for bot in visitor.get("/bots").json()] == [str(sample.id)]
    assert visitor.get("/meta").json()["has_accounts"] is True


def test_a_later_account_gets_its_own_agency(client, session) -> None:
    other = second_account(client)
    assert other.get("/account").json()["email"] == "second@agency.example"
    assert client.get("/account").json()["email"] == "owner@agency.example"
    assert session.scalar(select(func.count(User.agency_id.distinct()))) == 2


def test_signing_out_and_in_again(client, session) -> None:
    token = client.cookies[COOKIE]
    assert token not in str(session.scalars(select(UserSession.token_hash)).all())
    assert client.delete("/session").status_code == 204
    assert client.get("/account").status_code == 401
    # The old cookie is useless even if someone kept a copy.
    assert client.get("/account", headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401
    assert client.post("/session", json=SIGN_IN).status_code == 201
    assert client.get("/account").status_code == 200
    session.execute(update(UserSession).values(expires_at=datetime.now(UTC)))
    session.commit()
    assert client.get("/account").status_code == 401


def test_the_cookie_is_hidden_from_scripts_and_https_only_when_hosted(client, monkeypatch) -> None:
    cookie = client.post("/session", json=SIGN_IN).headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" not in cookie
    monkeypatch.setattr(get_settings(), "public_url", "https://botguard.example")
    assert "Secure" in client.post("/session", json=SIGN_IN).headers["set-cookie"]


def test_wrong_details_look_the_same_and_guessing_is_stopped(client, session) -> None:
    unknown = client.post("/session", json={**SIGN_IN, "email": "nobody@agency.example"})
    wrong = client.post("/session", json={**SIGN_IN, "password": "wrong"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()
    session.execute(update(User).values(failed_sign_ins=9))
    session.commit()
    assert client.post("/session", json={**SIGN_IN, "password": "wrong"}).status_code == 401
    assert client.post("/session", json=SIGN_IN).status_code == 429
    session.execute(update(User).values(locked_until=datetime.now(UTC) - timedelta(seconds=1)))
    session.commit()
    assert client.post("/session", json=SIGN_IN).status_code == 201


@pytest.mark.parametrize(
    "changes",
    [
        {"password": "short"},
        {"email": "not an email"},
        {"email": "a@b.example\r\nBcc: x@y.example"},
        {"timezone": "Mars/Olympus"},
        {"agency_name": " "},
    ],
)
def test_bad_sign_ups_are_refused(visitor, session, changes) -> None:
    response = visitor.post("/account", json=ACCOUNT | changes)
    assert response.status_code == 422
    assert ACCOUNT["password"] not in response.text
    assert session.scalar(select(func.count()).select_from(User)) == 0


def test_an_email_works_once(client, session) -> None:
    response = TestClient(client.app).post("/account", json=ACCOUNT)
    assert (response.status_code, response.json()["error"]["code"]) == (409, "email_taken")
    assert session.scalar(select(func.count()).select_from(Agency)) == 1


def test_sign_up_can_be_closed_after_the_first_account(visitor, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "allow_sign_up", False)
    assert visitor.get("/meta").json()["sign_up_open"] is True
    assert visitor.post("/account", json=ACCOUNT).status_code == 201
    assert visitor.get("/meta").json()["sign_up_open"] is False
    response = visitor.post("/account", json={**ACCOUNT, "email": "b@agency.example"})
    assert (response.status_code, response.json()["error"]["code"]) == (403, "sign_up_closed")


def test_changing_the_password_signs_out_other_browsers(client) -> None:
    other = TestClient(client.app)
    other.post("/session", json=SIGN_IN)
    change = {"new_password": "another password"}
    assert client.patch("/account", json=change).status_code == 422
    change["current_password"] = ACCOUNT["password"]
    assert client.patch("/account", json=change).status_code == 200
    assert client.get("/account").status_code == 200
    assert other.get("/account").status_code == 401
    assert other.post("/session", json=SIGN_IN).status_code == 401


def test_settings_are_saved(client) -> None:
    change = {"agency_name": "New name", "timezone": "Europe/London", "wants_alerts": False}
    assert client.patch("/account", json=change).json() == {**change, "email": ACCOUNT["email"]}
    assert client.get("/account").json()["agency_name"] == "New name"


def test_a_forgotten_password_can_be_reset_on_the_server(client, session) -> None:
    assert not set_password(session, "nobody@agency.example", "another password")
    assert set_password(session, " OWNER@agency.example", "another password")
    assert client.get("/account").status_code == 401
    assert client.post("/session", json={**SIGN_IN, "password": "another password"}).is_success


def test_deleting_an_account_leaves_nothing_behind(client, sample, session) -> None:
    other = second_account(client)
    client.post(f"/bots/{sample.id}/runs")
    agency_id = sample.agency_id
    assert client.post("/account/delete", json={"password": "wrong"}).status_code == 422
    assert client.post("/account/delete", json={"password": ACCOUNT["password"]}).is_success
    assert client.get("/account").status_code == 401
    for table in Base.metadata.sorted_tables:
        column = table.c.id if table.name == "agencies" else table.c.agency_id
        rows = select(func.count()).select_from(table).where(column == agency_id)
        assert session.scalar(rows) == 0, table.name
    assert len(other.get("/bots").json()) == 1
