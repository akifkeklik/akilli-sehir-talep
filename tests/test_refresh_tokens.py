"""Refresh token: rotation, tekrar kullanım (hırsızlık) tespiti, logout ve süre dolumu."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_token
from app.db.base import utcnow
from app.models.refresh_token import RefreshToken

LOGIN = {"email": "vatandas1@akillisehir.demo", "password": "Vatandas123!"}


def _login(client: TestClient) -> dict:
    response = client.post("/api/v1/auth/login", json=LOGIN)
    assert response.status_code == 200, response.text
    return response.json()


def _refresh(client: TestClient, token: str):  # type: ignore[no-untyped-def]
    return client.post("/api/v1/auth/refresh", json={"refresh_token": token})


def test_login_returns_short_access_and_refresh_token(client: TestClient) -> None:
    body = _login(client)
    assert body["expires_in"] == 15 * 60
    assert body["refresh_expires_in"] == 7 * 24 * 3600
    assert len(body["refresh_token"]) >= 40


def test_refresh_rotates_tokens_and_new_access_token_works(client: TestClient) -> None:
    first = _login(client)
    response = _refresh(client, first["refresh_token"])
    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == LOGIN["email"]


def test_reused_refresh_token_revokes_whole_family(client: TestClient) -> None:
    """Saldırgan eski token'ı çaldı ve kullandı: tüm zincir kapanır, yeni token da geçersizleşir."""
    first = _login(client)
    second = _refresh(client, first["refresh_token"]).json()

    reuse = _refresh(client, first["refresh_token"])
    assert reuse.status_code == 401
    assert "Güvenlik" in reuse.json()["error"]["message"]

    assert _refresh(client, second["refresh_token"]).status_code == 401


def test_other_sessions_survive_reuse_detection(client: TestClient) -> None:
    """Başka cihazdaki oturum (ayrı aile) etkilenmez."""
    phone = _login(client)
    laptop = _login(client)
    _refresh(client, phone["refresh_token"])
    _refresh(client, phone["refresh_token"])  # tekrar kullanım -> telefon zinciri kapanır
    assert _refresh(client, laptop["refresh_token"]).status_code == 200


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    tokens = _login(client)
    response = client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 204
    assert _refresh(client, tokens["refresh_token"]).status_code == 401


def test_logout_with_unknown_token_is_idempotent(client: TestClient) -> None:
    response = client.post("/api/v1/auth/logout", json={"refresh_token": "x" * 40})
    assert response.status_code == 204


def test_expired_refresh_token_rejected(client: TestClient, db: Session) -> None:
    tokens = _login(client)
    record = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == hash_token(tokens["refresh_token"]))).one()
    record.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    response = _refresh(client, tokens["refresh_token"])
    assert response.status_code == 401
    assert "süresi doldu" in response.json()["error"]["message"]


def test_refresh_token_stored_only_as_hash(client: TestClient, db: Session) -> None:
    tokens = _login(client)
    stored = db.scalars(select(RefreshToken.token_hash)).all()
    assert tokens["refresh_token"] not in stored
    assert hash_token(tokens["refresh_token"]) in stored


def test_unknown_or_malformed_refresh_token(client: TestClient) -> None:
    assert _refresh(client, "y" * 40).status_code == 401
    assert _refresh(client, "short").status_code == 422


def test_refresh_token_cannot_be_used_as_access_token(client: TestClient) -> None:
    tokens = _login(client)
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert response.status_code == 401
