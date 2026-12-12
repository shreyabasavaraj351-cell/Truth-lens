import auth
import auth_routes
import db
import main
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    database_path = str(tmp_path / "accounts.db")
    monkeypatch.setattr(main, "DB", database_path)
    monkeypatch.setattr(db, "DB_PATH", database_path)
    main._init_db()
    auth_routes._attempts.clear()
    with TestClient(main.app) as test_client:
        yield test_client


def register(client, email="person@example.com", password="safe-pass-123", name="Test User"):
    response = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    return response


def bearer(result):
    return {"Authorization": f"Bearer {result['access_token']}"}


def test_register_and_duplicate_email(client):
    response = register(client, email="Person@Example.com")
    assert response.status_code == 200
    result = response.json()
    assert result["user"]["email"] == "person@example.com"
    assert "password_hash" not in result["user"]
    assert "password" not in result["user"]

    duplicate = register(client, email="person@example.com")
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Unable to create an account with those details."


def test_register_validates_email_and_password_length(client):
    invalid_email = register(client, email="not-an-email")
    assert invalid_email.status_code == 400
    short_password = register(client, email="short@example.com", password="short")
    assert short_password.status_code == 400


def test_login_rejects_wrong_password_and_has_generic_message(client):
    register(client)
    response = client.post(
        "/auth/login",
        json={"email": "person@example.com", "password": "wrong-password"},
    )
    missing = client.post(
        "/auth/login",
        json={"email": "missing@example.com", "password": "wrong-password"},
    )
    assert response.status_code == missing.status_code == 401
    assert response.json() == missing.json() == {"detail": "Invalid email or password"}


def test_login_and_me_endpoints(client):
    register(client)
    response = client.post(
        "/auth/login",
        json={"email": "PERSON@example.com", "password": "safe-pass-123"},
    )
    assert response.status_code == 200
    token_headers = bearer(response.json())
    me = client.get("/auth/me", headers=token_headers)
    assert me.status_code == 200
    assert me.json()["email"] == "person@example.com"
    assert client.put("/auth/me", headers=token_headers, json={"name": "Updated"}).json()["name"] == "Updated"


def test_protected_history_rejects_guest(client):
    response = client.get("/me/history")
    assert response.status_code == 401


def test_guest_check_still_works_without_creating_account_history(client, monkeypatch):
    monkeypatch.setattr(
        main.lang_utils,
        "prepare_for_verification",
        lambda text, lang="en": {
            "verify_text": text,
            "was_translated": False,
            "detected_lang": "en",
            "reason": "",
        },
    )
    monkeypatch.setattr(main.text_engine, "analyze", lambda text: {"fake_score": 0.2, "reasons": []})
    monkeypatch.setattr(
        main,
        "build_verify_part",
        lambda text, lang="en", title="": (
            {"fake_score": 0.4, "evidence": False, "reasons": []},
            [],
        ),
    )
    response = client.post(
        "/check-text",
        json={"text": "Bengaluru is a major Indian city.", "lang": "en"},
    )
    assert response.status_code == 200
    assert response.json()["verdict"] == "Uncertain"
    assert db.list_community_reports(db_path=main.DB) == []


def test_signed_in_check_is_saved_and_history_is_isolated(client, monkeypatch):
    user_a = register(client, email="a@example.com").json()
    user_b = register(client, email="b@example.com").json()
    monkeypatch.setattr(
        main.lang_utils,
        "prepare_for_verification",
        lambda text, lang="en": {
            "verify_text": text,
            "was_translated": False,
            "detected_lang": "en",
            "reason": "",
        },
    )
    monkeypatch.setattr(main.text_engine, "analyze", lambda text: {"fake_score": 0.2, "reasons": []})
    monkeypatch.setattr(
        main,
        "build_verify_part",
        lambda text, lang="en", title="": (
            {"fake_score": 0.4, "evidence": False, "reasons": []},
            [],
        ),
    )
    checked = client.post(
        "/check-text",
        headers=bearer(user_a),
        json={"text": "Bengaluru is a major Indian city.", "lang": "en"},
    )
    assert checked.status_code == 200

    history_a = client.get("/me/history", headers=bearer(user_a)).json()
    history_b = client.get("/me/history", headers=bearer(user_b)).json()
    assert history_a["total"] == 1
    assert history_a["items"][0]["content"] == "Bengaluru is a major Indian city."
    assert history_b["total"] == 0
    item_id = history_a["items"][0]["id"]
    assert client.get(f"/me/history/{item_id}", headers=bearer(user_b)).status_code == 404


def test_history_items_can_be_deleted(client):
    account = register(client).json()
    db.save_report(
        content="A saved claim.",
        verdict="Uncertain",
        user_id=account["user"]["id"],
        db_path=main.DB,
    )
    headers = bearer(account)
    item_id = client.get("/me/history", headers=headers).json()["items"][0]["id"]
    assert client.delete(f"/me/history/{item_id}", headers=headers).status_code == 200
    assert client.get("/me/history", headers=headers).json()["total"] == 0


def test_clear_history_endpoint(client):
    account = register(client).json()
    db.save_report(content="One", verdict="Fake", user_id=account["user"]["id"], db_path=main.DB)
    db.save_report(content="Two", verdict="Real", user_id=account["user"]["id"], db_path=main.DB)
    cleared = client.delete("/me/history", headers=bearer(account))
    assert cleared.status_code == 200
    assert cleared.json()["deleted"] == 2
    assert client.get("/me/history", headers=bearer(account)).json()["total"] == 0


def test_change_password_requires_current_password(client):
    account = register(client).json()
    headers = bearer(account)
    wrong = client.post(
        "/auth/change-password",
        headers=headers,
        json={"current_password": "wrong-password", "new_password": "new-safe-pass"},
    )
    assert wrong.status_code == 400
    changed = client.post(
        "/auth/change-password",
        headers=headers,
        json={"current_password": "safe-pass-123", "new_password": "new-safe-pass"},
    )
    assert changed.status_code == 200
    assert client.post(
        "/auth/login",
        json={"email": "person@example.com", "password": "new-safe-pass"},
    ).status_code == 200


def test_delete_account_removes_private_history(client):
    account = register(client).json()
    user_id = account["user"]["id"]
    db.save_report(content="Private", verdict="Fake", user_id=user_id, db_path=main.DB)

    deleted = client.request(
        "DELETE",
        "/auth/me",
        headers=bearer(account),
        json={"password": "safe-pass-123"},
    )
    assert deleted.status_code == 200
    assert db.get_user_by_id(user_id) is None
    assert db.list_user_history(user_id)["total"] == 0
    assert client.get("/auth/me", headers=bearer(account)).status_code == 401


def test_admin_routes_are_forbidden_for_regular_users(client):
    account = register(client).json()
    headers = bearer(account)
    assert client.get("/admin/users", headers=headers).status_code == 403
    assert client.get("/admin/stats", headers=headers).status_code == 403
    assert client.put(
        "/admin/users/1/active",
        headers=headers,
        json={"is_active": False},
    ).status_code == 403


def test_auth_attempts_are_rate_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(auth, "AUTH_RATE_LIMIT_REQUESTS", 1)
    auth_routes._attempts.clear()
    payload = {"email": "missing@example.com", "password": "wrong-password"}
    assert client.post("/auth/login", json=payload).status_code == 401
    assert client.post("/auth/login", json=payload).status_code == 429


def test_admin_email_gets_admin_role(client, monkeypatch):
    monkeypatch.setattr(auth, "ADMIN_EMAIL", "boss@example.com")
    account = register(client, email="Boss@Example.com").json()
    assert account["user"]["role"] == "admin"
    assert client.get("/admin/stats", headers=bearer(account)).status_code == 200
