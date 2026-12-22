"""Girdi doğrulama, SQL Injection ve XSS ile ilgili testler."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User
from app.repositories.request_repository import escape_like
from tests.conftest import WATER_REQUEST, create_request

SQLI_PAYLOADS = [
    "' OR '1'='1",
    "admin@akillisehir.demo' --",
    "'; DROP TABLE users; --",
    "\" OR 1=1 --",
]


@pytest.mark.parametrize("payload", SQLI_PAYLOADS)
def test_sql_injection_in_login_is_rejected(client: TestClient, db: Session, payload: str) -> None:
    response = client.post("/api/v1/auth/login", json={"email": payload, "password": payload})
    assert response.status_code == 401
    assert db.scalar(select(func.count(User.id))) == 5  # tablo sağlam


@pytest.mark.parametrize("payload", SQLI_PAYLOADS)
def test_sql_injection_in_search_is_harmless(
    client: TestClient, citizen: dict[str, str], admin: dict[str, str], db: Session, payload: str
) -> None:
    create_request(client, citizen)
    response = client.get("/api/v1/requests", params={"search": payload}, headers=admin)
    assert response.status_code == 200
    assert response.json()["total"] == 0  # enjeksiyon tüm satırları döndürmedi
    assert db.scalar(select(func.count(User.id))) == 5


def test_like_wildcards_are_escaped(client: TestClient, citizen: dict[str, str], admin: dict[str, str]) -> None:
    create_request(client, citizen)
    assert client.get("/api/v1/requests", params={"search": "%%"}, headers=admin).json()["total"] == 0
    assert escape_like("50%_a") == "50\\%\\_a"


def test_sql_injection_in_tracking_code_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/requests/track/' OR 1=1 --")
    assert response.status_code == 422


def test_xss_payload_is_stored_as_plain_text(client: TestClient, citizen: dict[str, str]) -> None:
    """API veriyi olduğu gibi JSON olarak döndürür; HTML olarak yorumlanmaz.
    Arayüz tarafında tüm metinler textContent ile yazılır ve CSP satır içi script'i engeller."""
    payload = {**WATER_REQUEST, "title": "<script>alert('xss')</script> su borusu"}
    created = create_request(client, citizen, payload)
    assert created["title"] == payload["title"]
    response = client.get(f"/api/v1/requests/{created['id']}", headers=citizen)
    assert response.headers["content-type"].startswith("application/json")


def test_security_headers_present(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "script-src 'self'" in response.headers["content-security-policy"]


def test_validation_error_format(client: TestClient, citizen: dict[str, str]) -> None:
    response = client.post(
        "/api/v1/requests",
        json={"title": "abc", "description": "", "district": "X", "neighborhood": ""},
        headers=citizen,
    )
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"
    fields = {d["field"] for d in body["error"]["details"]}
    assert {"title", "description", "district", "neighborhood"} <= fields


def test_unknown_fields_rejected(client: TestClient, citizen: dict[str, str]) -> None:
    """İstemci status/priority/department gibi alanları kendisi belirleyemez."""
    response = client.post(
        "/api/v1/requests", json={**WATER_REQUEST, "status": "RESOLVED", "department_id": 3}, headers=citizen
    )
    assert response.status_code == 422


def test_malformed_json_returns_422(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", content="{bozuk json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


def test_unknown_route_standard_404(client: TestClient) -> None:
    response = client.get("/api/v1/olmayan-yol")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_password_is_hashed(db: Session) -> None:
    user = db.scalars(select(User).where(User.email == "vatandas1@akillisehir.demo")).one()
    assert user.password_hash.startswith("$2b$")
    assert "Vatandas123!" not in user.password_hash
