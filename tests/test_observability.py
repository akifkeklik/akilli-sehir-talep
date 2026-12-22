"""Loglama ve izleme: istek kimliği, JSON log, Prometheus metrikleri, sağlık uçları."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.core.config import get_settings
from app.core.logging import JsonFormatter, RequestIdFilter, request_id_var
from tests.conftest import create_request


def test_every_response_has_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/departments")
    assert len(response.headers["X-Request-ID"]) == 32


def test_valid_incoming_request_id_is_kept(client: TestClient) -> None:
    response = client.get("/api/v1/departments", headers={"X-Request-ID": "istemci-abc-12345"})
    assert response.headers["X-Request-ID"] == "istemci-abc-12345"


def test_malicious_request_id_is_replaced(client: TestClient) -> None:
    """Log satırına sahte satır enjekte edilemesin diye biçim dışı kimlikler reddedilir."""
    response = client.get("/api/v1/departments", headers={"X-Request-ID": "kotu id; level=ERROR"})
    assert response.headers["X-Request-ID"] != "kotu id; level=ERROR"


def test_error_body_contains_same_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_json_formatter_outputs_parseable_line_with_context() -> None:
    request_id_var.set("test-request-0001")
    record = logging.LogRecord("akillisehir", logging.INFO, __file__, 1, "Talep oluşturuldu", None, None)
    record.tracking_code = "AST-2612-ABCDEF"
    RequestIdFilter().filter(record)
    entry = json.loads(JsonFormatter().format(record))
    assert entry["message"] == "Talep oluşturuldu"
    assert entry["request_id"] == "test-request-0001"
    assert entry["tracking_code"] == "AST-2612-ABCDEF"
    assert entry["level"] == "INFO"


def test_metrics_use_route_template_not_raw_url(client: TestClient, citizen: dict[str, str]) -> None:
    created = create_request(client, citizen)
    client.get(f"/api/v1/requests/{created['id']}", headers=citizen)
    body = client.get("/metrics").text
    assert 'route="/api/v1/requests/{request_id}"' in body
    assert f'route="/api/v1/requests/{created["id"]}"' not in body
    assert "http_request_duration_seconds_bucket" in body
    assert "akillisehir_citizen_requests_created_total" in body


def test_unknown_paths_share_one_label(client: TestClient) -> None:
    client.get("/wp-admin/rastgele-bot-istegi")
    assert 'route="unmatched"' in client.get("/metrics").text


def test_failed_login_counter_increments(client: TestClient) -> None:
    def failed() -> float:
        return REGISTRY.get_sample_value("akillisehir_auth_events_total", {"event": "login_failed"}) or 0.0

    before = failed()
    client.post("/api/v1/auth/login", json={"email": "vatandas1@akillisehir.demo", "password": "yanlis"})
    assert failed() == before + 1


def test_metrics_token_protects_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "metrics_token", "gizli-metrik-tokeni")
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer yanlis"}).status_code == 401
    ok = client.get("/metrics", headers={"Authorization": "Bearer gizli-metrik-tokeni"})
    assert ok.status_code == 200


def test_metrics_can_be_disabled(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "metrics_enabled", False)
    assert client.get("/metrics").status_code == 404


def test_liveness_and_readiness(client: TestClient) -> None:
    assert client.get("/health/live").json() == {"status": "ok"}
    ready = client.get("/health").json()
    assert ready["database"] == "ok"
    assert ready["rate_limit_store"] == "memory"
