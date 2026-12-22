"""Kayan pencere (sliding window) hız sınırlayıcı: bellek veya Redis.

Neden? Giriş uç noktasına saniyede yüzlerce parola denemesi (brute force), kayıt uç noktasına
sahte hesap yağmuru veya takip kodu tahmin etme saldırıları yapılabilir.

Nasıl çalışır? Her istemci (IP) için son N saniyedeki isteklerin zaman damgaları tutulur.
Yeni istek geldiğinde pencerenin dışında kalan eski damgalar atılır; kalan sayı limite
ulaşmışsa istek 429 Too Many Requests ile reddedilir.

İki depo var:
- MemoryBackend: süreç belleği. Tek sunucu için yeterli, ek servis gerektirmez.
- RedisBackend: tüm sunucular aynı sayacı paylaşır. REDIS_URL tanımlıysa kullanılır.
  Redis'e ulaşılamazsa istekler engellenmez; o sunucu geçici olarak kendi belleğine düşer
  (fail-open + yedek). Böylece Redis arızası tüm sistemi durdurmaz ama koruma da kalkmaz.
"""

from __future__ import annotations

import logging
import math
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from typing import Protocol

import redis
from fastapi import Request
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.metrics import RATE_LIMITED

logger = logging.getLogger(__name__)


class RateLimitError(AppError):
    status_code = 429
    code = "RATE_LIMITED"

    def __init__(self, retry_after: int) -> None:
        super().__init__(
            f"Çok fazla istek gönderdiniz. Lütfen {retry_after} saniye sonra tekrar deneyin.",
            details={"retry_after": retry_after},
        )
        self.headers = {"Retry-After": str(retry_after)}


def parse_limit(spec: str) -> tuple[int, int]:
    """'10/60' -> (10 istek, 60 saniye)."""
    count, _, seconds = spec.partition("/")
    limit, window = int(count), int(seconds)
    if limit < 1 or window < 1:
        raise ValueError(f"Geçersiz hız limiti: {spec!r}")
    return limit, window


class RateLimitBackend(Protocol):
    def hit(self, key: str, limit: int, window: int) -> tuple[bool, int]:
        """İsteği kaydeder. (izin_var_mı, kaç_saniye_sonra_tekrar) döner."""
        ...

    def reset(self) -> None: ...


class MemoryBackend:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    def hit(self, key: str, limit: int, window: int) -> tuple[bool, int]:
        now = self._clock()
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= now - window:
                bucket.popleft()
            if len(bucket) >= limit:
                return False, max(1, math.ceil(bucket[0] + window - now))
            bucket.append(now)
            self._calls += 1
            if self._calls % 1000 == 0:
                self._evict_idle(now, window)
            return True, 0

    def _evict_idle(self, now: float, window: int) -> None:
        """Bellek sızıntısını önlemek için uzun süredir istek atmayan anahtarları siler."""
        for key in [k for k, b in self._hits.items() if not b or b[-1] <= now - window]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# Redis'te her anahtar bir "sorted set": üyeler istek kimlikleri, skorlar zaman damgası (ms).
# Betik Redis içinde tek adımda (atomik) çalışır; iki sunucu aynı anda sayıp limiti aşamaz.
# Zaman Redis'in kendi saatinden alınır, sunucuların saatleri farklı olsa da sonuç tutarlıdır.
_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local member = ARGV[3]
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
if redis.call('ZCARD', key) >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return {0, tonumber(oldest[2]) + window - now}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, window)
return {1, 0}
"""


class RedisBackend:
    KEY_PREFIX = "rl:"

    def __init__(self, client: redis.Redis, fallback: MemoryBackend | None = None) -> None:
        self._client = client
        self._script = client.register_script(_SLIDING_WINDOW_LUA)
        self._fallback = fallback or MemoryBackend()
        self._last_warning = 0.0

    @classmethod
    def from_url(cls, url: str) -> RedisBackend:
        # Kısa zaman aşımı, tekrar deneme yok: Redis yanıt vermezse kullanıcı beklemez, yedeğe düşülür.
        client = redis.Redis.from_url(
            url, socket_timeout=0.5, socket_connect_timeout=0.5, retry=Retry(NoBackoff(), 0)
        )
        return cls(client)

    def hit(self, key: str, limit: int, window: int) -> tuple[bool, int]:
        try:
            allowed, retry_ms = self._script(
                keys=[self.KEY_PREFIX + key], args=[window * 1000, limit, uuid.uuid4().hex]
            )
        except redis.RedisError:
            self._warn_once_per_minute()
            return self._fallback.hit(key, limit, window)
        return bool(allowed), 0 if allowed else max(1, math.ceil(int(retry_ms) / 1000))

    def _warn_once_per_minute(self) -> None:
        now = time.monotonic()
        if now - self._last_warning > 60:
            self._last_warning = now
            logger.warning("Redis'e ulaşılamadı; hız sınırı geçici olarak sunucu belleğinde tutuluyor")

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except redis.RedisError:
            return False

    def reset(self) -> None:
        self._fallback.reset()
        try:
            keys = list(self._client.scan_iter(match=self.KEY_PREFIX + "*", count=500))
            if keys:
                self._client.delete(*keys)
        except redis.RedisError:
            pass


class SlidingWindowRateLimiter:
    """Bir uç noktanın limiti (ör. login: 10 istek / 60 sn). Sayım işi depoya (backend) devredilir."""

    def __init__(
        self,
        limit: int,
        window_seconds: int,
        backend: RateLimitBackend | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self.backend: RateLimitBackend = backend or MemoryBackend(clock)

    def hit(self, key: str) -> tuple[bool, int]:
        return self.backend.hit(key, self.limit, self.window)

    def reset(self) -> None:
        self.backend.reset()


_limiters: dict[str, SlidingWindowRateLimiter] = {}
_shared_backend: RateLimitBackend | None = None


def shared_backend() -> RateLimitBackend:
    """REDIS_URL tanımlıysa Redis, değilse bellek. Uygulama boyunca tek örnek."""
    global _shared_backend
    if _shared_backend is None:
        url = get_settings().redis_url
        _shared_backend = RedisBackend.from_url(url) if url else MemoryBackend()
    return _shared_backend


def get_limiter(name: str, spec: str) -> SlidingWindowRateLimiter:
    if name not in _limiters:
        limit, window = parse_limit(spec)
        _limiters[name] = SlidingWindowRateLimiter(limit, window, backend=shared_backend())
    return _limiters[name]


def reset_all_limiters() -> None:
    shared_backend().reset()


def client_ip(request: Request) -> str:
    settings = get_settings()
    if settings.trust_proxy_headers:
        # Yalnızca güvenilir bir reverse proxy arkasında açılmalı; aksi halde başlık sahtelenebilir.
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, spec: str) -> Callable[[Request], None]:
    """FastAPI dependency üretir. Kullanım: dependencies=[Depends(rate_limit("login", "10/60"))]."""
    limiter = get_limiter(name, spec)

    def _dependency(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        allowed, retry_after = limiter.hit(f"{name}:{client_ip(request)}")
        if not allowed:
            RATE_LIMITED.labels(limiter=name).inc()
            logger.warning("Hız sınırı aşıldı", extra={"limiter": name, "retry_after": retry_after})
            raise RateLimitError(retry_after)

    return _dependency
