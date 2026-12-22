from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.rate_limit import SlidingWindowRateLimiter, get_limiter, parse_limit


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_sliding_window_allows_up_to_limit_then_blocks() -> None:
    clock = FakeClock()
    limiter = SlidingWindowRateLimiter(limit=3, window_seconds=60, clock=clock)
    assert [limiter.hit("ip")[0] for _ in range(3)] == [True, True, True]
    allowed, retry_after = limiter.hit("ip")
    assert allowed is False
    assert retry_after == 60


def test_window_slides_and_frees_slots() -> None:
    clock = FakeClock()
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60, clock=clock)
    limiter.hit("ip")  # t=1000
    clock.now += 30
    limiter.hit("ip")  # t=1030
    assert limiter.hit("ip")[0] is False
    clock.now += 31  # t=1061: ilk istek pencereden çıktı
    assert limiter.hit("ip")[0] is True
    allowed, retry_after = limiter.hit("ip")
    assert allowed is False and retry_after == 29  # ikinci istek 1090'da düşer


def test_keys_are_independent() -> None:
    limiter = SlidingWindowRateLimiter(limit=1, window_seconds=60, clock=FakeClock())
    assert limiter.hit("1.1.1.1")[0] is True
    assert limiter.hit("2.2.2.2")[0] is True
    assert limiter.hit("1.1.1.1")[0] is False


@pytest.mark.parametrize("spec", ["0/60", "10/0", "abc", "10"])
def test_invalid_spec_rejected(spec: str) -> None:
    with pytest.raises(ValueError):
        parse_limit(spec)


def test_login_endpoint_returns_429(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Brute-force koruması: limit aşılınca 429 + Retry-After, standart hata formatıyla."""
    monkeypatch.setattr(get_limiter("login", "10/60"), "limit", 3)
    body = {"email": "vatandas1@akillisehir.demo", "password": "yanlis-parola"}
    statuses = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(3)]
    assert statuses == [401, 401, 401]

    blocked = client.post("/api/v1/auth/login", json=body)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    error = blocked.json()["error"]
    assert error["code"] == "RATE_LIMITED"
    assert error["details"]["retry_after"] > 0

    # Doğru parola bile engellenir: saldırgan limiti aşınca denemeye devam edemez.
    ok_body = {"email": "vatandas1@akillisehir.demo", "password": "Vatandas123!"}
    assert client.post("/api/v1/auth/login", json=ok_body).status_code == 429


def test_tracking_endpoint_is_rate_limited(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_limiter("track", "30/60"), "limit", 2)
    codes = [client.get("/api/v1/requests/track/AST-0000-AAAAAA").status_code for _ in range(3)]
    assert codes == [404, 404, 429]


def test_rate_limit_can_be_disabled(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_limiter("track", "30/60"), "limit", 1)
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
    codes = [client.get("/api/v1/requests/track/AST-0000-AAAAAA").status_code for _ in range(3)]
    assert codes == [404, 404, 404]
