import io

import auth_routes
import db
import main
import pytest
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture
def client(tmp_path, monkeypatch):
    database_path = str(tmp_path / "shares.db")
    monkeypatch.setattr(main, "DB", database_path)
    monkeypatch.setattr(db, "DB_PATH", database_path)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://truthlens.example")
    main._init_db()
    auth_routes._attempts.clear()
    main._rate_buckets.clear()
    with TestClient(main.app) as test_client:
        yield test_client


def create_card(client, **overrides):
    body = {
        "verdict": "Uncertain",
        "confidence": 57,
        "fake_score": 0.43,
        "reasons": ["A source supports part of the claim."],
        "sources": [{"url": "https://example.org/article", "publisher": "Example"}],
        "claim_text": "The claim being checked.",
    }
    body.update(overrides)
    response = client.post("/card", json=body)
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("verdict", "claim"),
    [
        ("Fake", "A made-up claim."),
        ("Real", "India's Constitution came into effect on 26 January 1950."),
        ("Uncertain", "A claim with insufficient evidence."),
        ("Real", "\u092d\u093e\u0930\u0924 \u0915\u093e \u0938\u0902\u0935\u093f\u0927\u093e\u0928 26 \u091c\u0928\u0935\u0930\u0940 1950 \u0915\u094b \u0932\u093e\u0917\u0942 \u0939\u0941\u0906\u0964"),
        ("Real", "\u0cad\u0cbe\u0cb0\u0ca4\u0ca6 \u0cb8\u0c82\u0cb5\u0cbf\u0ca7\u0cbe\u0ca8\u0cb5\u0cc1 1950\u0cb0 \u0c9c\u0ca8\u0cb5\u0cb0\u0cbf 26\u0cb0\u0c82\u0ca6\u0cc1 \u0c9c\u0cbe\u0cb0\u0cbf\u0c97\u0cc6 \u0cac\u0c82\u0ca4\u0cc1."),
        ("Fake", "Long claim. " * 1200),
    ],
)
def test_card_png_supports_verdicts_languages_and_long_text(client, verdict, claim):
    created = create_card(client, verdict=verdict, claim_text=claim)
    response = client.get(f"/card/{created['public_id']}.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    image = Image.open(io.BytesIO(response.content))
    assert image.size == (1080, 1080)


def test_share_page_escapes_user_text(client):
    created = create_card(
        client,
        claim_text='<script>alert("x")</script>" onload="alert(1)',
    )
    response = client.get(f"/r/{created['public_id']}")
    assert response.status_code == 200
    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text
    assert 'onload="alert(1)' not in response.text
    assert f"https://truthlens.example/card/{created['public_id']}.png" in response.text


def test_guest_share_requires_delete_token_and_deleted_share_returns_404(client):
    created = create_card(client)
    public_id = created["public_id"]

    denied = client.request("DELETE", f"/r/{public_id}", json={"delete_token": "wrong"})
    assert denied.status_code == 403
    deleted = client.request(
        "DELETE",
        f"/r/{public_id}",
        json={"delete_token": created["delete_token"]},
    )
    assert deleted.status_code == 200
    assert client.get(f"/r/{public_id}").status_code == 404
    assert client.get(f"/card/{public_id}.png").status_code == 404


def test_media_share_hides_claim_by_default(client):
    created = create_card(client, check_type="video", claim_text="Private caption")
    page = client.get(f"/r/{created['public_id']}")
    assert page.status_code == 200
    card = client.get(f"/card/{created['public_id']}.png")
    assert card.status_code == 200
    report = db.get_share_by_public_id(created["public_id"])
    assert report["content"] == ""
    assert report["include_claim"] is False


def test_signed_in_owner_can_delete_share_and_other_user_cannot(client):
    first = client.post(
        "/auth/register",
        json={"name": "First", "email": "first@example.com", "password": "safe-pass-123"},
    ).json()
    second = client.post(
        "/auth/register",
        json={"name": "Second", "email": "second@example.com", "password": "safe-pass-123"},
    ).json()
    owner_headers = {"Authorization": f"Bearer {first['access_token']}"}
    other_headers = {"Authorization": f"Bearer {second['access_token']}"}

    response = client.post(
        "/card",
        headers=owner_headers,
        json={"verdict": "Real", "confidence": 90, "include_claim": False},
    )
    assert response.status_code == 200
    public_id = response.json()["public_id"]
    assert "delete_token" not in response.json()
    assert client.delete(f"/r/{public_id}", headers=other_headers).status_code == 403
    assert client.delete(f"/r/{public_id}", headers=owner_headers).status_code == 200

