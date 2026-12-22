"""Redis tabanlı hız sınırı.

Gerçek Redis testleri yalnızca TEST_REDIS_URL tanımlıysa çalışır (CI'da Redis servisi var).
Redis kapalıyken bellek yedeğine düşme testi her ortamda çalışır.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from app.core.rate_limit import RedisBackend, SlidingWindowRateLimiter

REDIS_URL = os.environ.get("TEST_REDIS_URL", "")
needs_redis = pytest.mark.skipif(not REDIS_URL, reason="TEST_REDIS_URL tanımlı değil")


def test_unreachable_redis_falls_back_to_memory() -> None:
    """Redis çökerse istekler engellenmez ama koruma da kalkmaz: sunucu kendi belleğinde sayar."""
    backend = RedisBackend.from_url("redis://127.0.0.1:1/0")
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60, backend=backend)
    assert backend.ping() is False
    assert [limiter.hit("ip")[0] for _ in range(3)] == [True, True, False]


@pytest.fixture
def redis_backend() -> Iterator[RedisBackend]:
    backend = RedisBackend.from_url(REDIS_URL)
    backend.reset()
    yield backend
    backend.reset()


@needs_redis
def test_redis_enforces_limit_with_retry_after(redis_backend: RedisBackend) -> None:
    limiter = SlidingWindowRateLimiter(limit=3, window_seconds=60, backend=redis_backend)
    assert [limiter.hit("login:1.2.3.4")[0] for _ in range(3)] == [True, True, True]
    allowed, retry_after = limiter.hit("login:1.2.3.4")
    assert allowed is False
    assert 1 <= retry_after <= 60


@needs_redis
def test_two_servers_share_the_same_counter(redis_backend: RedisBackend) -> None:
    """Asıl amaç: iki ayrı sunucu (iki ayrı bağlantı) aynı sayacı görür."""
    server_a = SlidingWindowRateLimiter(limit=2, window_seconds=60, backend=redis_backend)
    server_b = SlidingWindowRateLimiter(limit=2, window_seconds=60, backend=RedisBackend.from_url(REDIS_URL))
    assert server_a.hit("login:5.6.7.8")[0] is True
    assert server_b.hit("login:5.6.7.8")[0] is True
    assert server_a.hit("login:5.6.7.8")[0] is False
    assert server_b.hit("login:5.6.7.8")[0] is False


@needs_redis
def test_keys_expire_in_redis(redis_backend: RedisBackend) -> None:
    """Sayaç anahtarları pencere süresi sonunda kendiliğinden silinir; Redis belleği dolmaz."""
    SlidingWindowRateLimiter(limit=5, window_seconds=60, backend=redis_backend).hit("track:9.9.9.9")
    ttl_ms = redis_backend._client.pttl(RedisBackend.KEY_PREFIX + "track:9.9.9.9")
    assert 0 < int(ttl_ms) <= 60_000
