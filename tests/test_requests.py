from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CitizenRequest, RequestLog
from app.repositories.request_log_repository import RequestLogRepository
from tests.conftest import BUS_REQUEST, WATER_REQUEST, create_request


def test_create_request_routes_and_logs(client: TestClient, citizen: dict[str, str]) -> None:
    body = create_request(client, citizen)
    assert re.fullmatch(r"AST-\d{4}-[A-Z2-9]{6}", body["tracking_code"])
    assert body["department"]["code"] == "KOSKI"
    assert body["priority"] == "URGENT"  # "patladı" güvenlik kuralı
    assert body["status"] == "NEW"
    assert 0 < body["predicted_confidence"] <= 1

    detail = client.get(f"/api/v1/requests/{body['id']}", headers=citizen).json()
    assert len(detail["logs"]) == 1
    assert detail["logs"][0]["old_status"] is None
    assert detail["logs"][0]["new_status"] == "NEW"
    assert set(detail["allowed_next_statuses"]) == {"IN_PROGRESS", "REJECTED"}


def test_only_citizens_create_requests(client: TestClient, admin: dict[str, str]) -> None:
    assert client.post("/api/v1/requests", json=WATER_REQUEST, headers=admin).status_code == 403


def test_create_request_requires_auth(client: TestClient) -> None:
    assert client.post("/api/v1/requests", json=WATER_REQUEST).status_code == 401


def test_list_scoping_by_role(
    client: TestClient,
    citizen: dict[str, str],
    citizen2: dict[str, str],
    koski_staff: dict[str, str],
    ulasim_staff: dict[str, str],
    admin: dict[str, str],
) -> None:
    create_request(client, citizen, WATER_REQUEST)
    create_request(client, citizen2, BUS_REQUEST)

    def codes(headers: dict[str, str]) -> list[str]:
        return [r["department"]["code"] for r in client.get("/api/v1/requests", headers=headers).json()["items"]]

    assert codes(citizen) == ["KOSKI"]
    assert codes(citizen2) == ["ULASIM"]
    assert codes(koski_staff) == ["KOSKI"]
    assert codes(ulasim_staff) == ["ULASIM"]
    assert sorted(codes(admin)) == ["KOSKI", "ULASIM"]


def test_list_filters_and_pagination(client: TestClient, citizen: dict[str, str], admin: dict[str, str]) -> None:
    for _ in range(3):
        create_request(client, citizen, WATER_REQUEST)
    create_request(client, citizen, BUS_REQUEST)

    page = client.get("/api/v1/requests?page=1&page_size=2", headers=admin).json()
    assert page["total"] == 4 and page["pages"] == 2 and len(page["items"]) == 2

    urgent = client.get("/api/v1/requests?priority=URGENT", headers=admin).json()
    assert urgent["total"] == 3

    found = client.get("/api/v1/requests?search=otobüs", headers=admin).json()
    assert found["total"] == 1 and found["items"][0]["department"]["code"] == "ULASIM"

    new = client.get("/api/v1/requests?status=NEW", headers=admin).json()
    assert new["total"] == 4


def test_invalid_query_params_return_422(client: TestClient, admin: dict[str, str]) -> None:
    assert client.get("/api/v1/requests?status=SILINDI", headers=admin).status_code == 422
    assert client.get("/api/v1/requests?page_size=1000", headers=admin).status_code == 422
    assert client.get("/api/v1/requests?page=0", headers=admin).status_code == 422


def test_citizen_cannot_see_others_request(client: TestClient, citizen: dict[str, str], citizen2: dict[str, str]) -> None:
    created = create_request(client, citizen)
    response = client.get(f"/api/v1/requests/{created['id']}", headers=citizen2)
    assert response.status_code == 404  # var olduğu bile sızdırılmaz (IDOR)


def test_staff_of_other_department_forbidden(
    client: TestClient, citizen: dict[str, str], ulasim_staff: dict[str, str]
) -> None:
    created = create_request(client, citizen)  # KOSKI
    assert client.get(f"/api/v1/requests/{created['id']}", headers=ulasim_staff).status_code == 403
    response = client.patch(
        f"/api/v1/requests/{created['id']}/status", json={"status": "IN_PROGRESS"}, headers=ulasim_staff
    )
    assert response.status_code == 403


def test_status_update_writes_log(
    client: TestClient, citizen: dict[str, str], koski_staff: dict[str, str], db: Session
) -> None:
    created = create_request(client, citizen)
    url = f"/api/v1/requests/{created['id']}/status"

    first = client.patch(url, json={"status": "IN_PROGRESS", "note": "Ekip yolda"}, headers=koski_staff)
    assert first.status_code == 200
    second = client.patch(url, json={"status": "RESOLVED", "note": "Onarıldı"}, headers=koski_staff)
    assert second.status_code == 200

    body = second.json()
    assert body["status"] == "RESOLVED"
    assert body["allowed_next_statuses"] == []
    transitions = [(log["old_status"], log["new_status"]) for log in body["logs"]]
    assert transitions == [(None, "NEW"), ("NEW", "IN_PROGRESS"), ("IN_PROGRESS", "RESOLVED")]
    assert body["logs"][-1]["actor"]["role"] == "STAFF"
    assert db.scalar(select(func.count(RequestLog.id)).where(RequestLog.request_id == created["id"])) == 3


@pytest.mark.parametrize(
    ("steps", "expected_message_part"),
    [
        (["RESOLVED"], "geçilemez"),  # NEW -> RESOLVED yasak
        (["NEW"], "zaten"),  # aynı durum
        (["IN_PROGRESS", "RESOLVED", "IN_PROGRESS"], "geçilemez"),  # kapanmış talep
    ],
)
def test_invalid_transitions_return_400(
    client: TestClient,
    citizen: dict[str, str],
    admin: dict[str, str],
    steps: list[str],
    expected_message_part: str,
) -> None:
    created = create_request(client, citizen)
    url = f"/api/v1/requests/{created['id']}/status"
    response = None
    for step in steps:
        response = client.patch(url, json={"status": step, "note": "test"}, headers=admin)
    assert response is not None
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BUSINESS_RULE_VIOLATION"
    assert expected_message_part in response.json()["error"]["message"]


def test_reject_requires_note(client: TestClient, citizen: dict[str, str], admin: dict[str, str]) -> None:
    created = create_request(client, citizen)
    url = f"/api/v1/requests/{created['id']}/status"
    assert client.patch(url, json={"status": "REJECTED"}, headers=admin).status_code == 400
    assert client.patch(url, json={"status": "REJECTED", "note": "Mükerrer kayıt"}, headers=admin).status_code == 200


def test_status_update_is_atomic(
    client_no_raise: TestClient,
    citizen: dict[str, str],
    admin: dict[str, str],
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log yazımı başarısız olursa durum değişikliği de geri alınmalı (ACID - Atomicity)."""
    created = create_request(client_no_raise, citizen)

    def failing_add(self: RequestLogRepository, log: RequestLog) -> RequestLog:
        raise RuntimeError("Simüle edilmiş veritabanı hatası")

    monkeypatch.setattr(RequestLogRepository, "add", failing_add)
    response = client_no_raise.patch(
        f"/api/v1/requests/{created['id']}/status", json={"status": "IN_PROGRESS"}, headers=admin
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "Simüle" not in response.text  # iç hata detayı sızdırılmaz

    stored = db.get(CitizenRequest, created["id"])
    assert stored is not None and stored.status == "NEW"
    assert db.scalar(select(func.count(RequestLog.id)).where(RequestLog.request_id == created["id"])) == 1


def test_update_missing_request_404(client: TestClient, admin: dict[str, str]) -> None:
    response = client.patch("/api/v1/requests/999999/status", json={"status": "IN_PROGRESS"}, headers=admin)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_public_tracking(client: TestClient, citizen: dict[str, str]) -> None:
    created = create_request(client, citizen)
    response = client.get(f"/api/v1/requests/track/{created['tracking_code'].lower()}")
    assert response.status_code == 200
    body = response.json()
    assert body["tracking_code"] == created["tracking_code"]
    assert body["timeline"][0]["status"] == "NEW"
    assert "citizen" not in body and "description" not in body  # kişisel veri yok

    assert client.get("/api/v1/requests/track/AST-0000-ZZZZZZ").status_code == 404


def test_analytics_summary(
    client: TestClient, citizen: dict[str, str], admin: dict[str, str], koski_staff: dict[str, str]
) -> None:
    water = create_request(client, citizen, WATER_REQUEST)
    create_request(client, citizen, BUS_REQUEST)
    client.patch(f"/api/v1/requests/{water['id']}/status", json={"status": "IN_PROGRESS"}, headers=admin)
    client.patch(f"/api/v1/requests/{water['id']}/status", json={"status": "RESOLVED"}, headers=admin)

    summary = client.get("/api/v1/analytics/summary", headers=admin).json()
    assert summary["scope"] == "ALL"
    assert summary["total"] == 2
    assert summary["resolved_count"] == 1 and summary["open_count"] == 1
    assert summary["resolution_rate"] == 1.0
    assert summary["by_status"] == {"NEW": 1, "IN_PROGRESS": 0, "RESOLVED": 1, "REJECTED": 0}
    assert len(summary["by_department"]) == 6

    staff_summary = client.get("/api/v1/analytics/summary", headers=koski_staff).json()
    assert staff_summary["scope"] == "DEPARTMENT"
    assert staff_summary["total"] == 1
    assert [d["code"] for d in staff_summary["by_department"]] == ["KOSKI"]


def test_departments_and_health(client: TestClient) -> None:
    departments = client.get("/api/v1/departments").json()
    assert {d["code"] for d in departments} == {"KOSKI", "ULASIM", "ZABITA", "CEVRE", "PARK_BAHCE", "BILGI_ISLEM"}
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
