from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from fastapi.testclient import TestClient

from app.core.config import get_settings

NEW_USER = {"full_name": "Test Vatandaş", "email": "Yeni.Kisi@akillisehir.demo", "password": "GucluSifre1"}


def test_register_creates_citizen(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json=NEW_USER)
    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "CITIZEN"
    assert body["email"] == "yeni.kisi@akillisehir.demo"  # normalize edildi
    assert "password" not in body and "password_hash" not in body


def test_register_duplicate_email_returns_409(client: TestClient) -> None:
    assert client.post("/api/v1/auth/register", json=NEW_USER).status_code == 201
    response = client.post("/api/v1/auth/register", json={**NEW_USER, "email": NEW_USER["email"].upper()})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_register_cannot_choose_role(client: TestClient) -> None:
    """Mass-assignment koruması: istemci kendine ADMIN rolü veremez."""
    response = client.post("/api/v1/auth/register", json={**NEW_USER, "role": "ADMIN"})
    assert response.status_code == 422


def test_register_weak_password_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json={**NEW_USER, "password": "sadeceharf"})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "password"


def test_login_success_returns_jwt(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"email": "vatandas1@akillisehir.demo", "password": "Vatandas123!"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    payload = jwt.decode(body["access_token"], get_settings().jwt_secret_key, algorithms=["HS256"])
    assert payload["role"] == "CITIZEN"


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    response = client.post("/api/v1/auth/login", json={"email": "vatandas1@akillisehir.demo", "password": "yanlis123"})
    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert response.headers["www-authenticate"] == "Bearer"


def test_login_unknown_email_same_message(client: TestClient) -> None:
    """Kullanıcı numaralandırmasını önlemek için iki durumda aynı mesaj döner."""
    wrong_pw = client.post("/api/v1/auth/login", json={"email": "vatandas1@akillisehir.demo", "password": "x"})
    unknown = client.post("/api/v1/auth/login", json={"email": "yok@akillisehir.demo", "password": "x"})
    assert unknown.status_code == 401
    assert unknown.json()["error"]["message"] == wrong_pw.json()["error"]["message"]


def test_me_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_with_token(client: TestClient, koski_staff: dict[str, str]) -> None:
    response = client.get("/api/v1/auth/me", headers=koski_staff)
    assert response.status_code == 200
    assert response.json()["department"]["code"] == "KOSKI"


def test_tampered_token_rejected(client: TestClient, citizen: dict[str, str]) -> None:
    token = citizen["Authorization"].split()[1]
    forged = jwt.encode({"sub": "1", "role": "ADMIN", "type": "access", "iat": datetime.now(timezone.utc),
                         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                        "saldirganin-bildigi-baska-bir-anahtar-0123456789", algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}x"}).status_code == 401


def test_expired_token_rejected(client: TestClient) -> None:
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {"sub": "1", "role": "ADMIN", "type": "access", "iat": now - timedelta(hours=2), "exp": now - timedelta(hours=1)},
        get_settings().jwt_secret_key,
        algorithm="HS256",
    )
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert "süresi" in response.json()["error"]["message"]


def test_citizen_cannot_access_analytics_403(client: TestClient, citizen: dict[str, str]) -> None:
    response = client.get("/api/v1/analytics/summary", headers=citizen)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_citizen_cannot_update_status_403(client: TestClient, citizen: dict[str, str]) -> None:
    response = client.patch("/api/v1/requests/1/status", json={"status": "RESOLVED"}, headers=citizen)
    assert response.status_code == 403
