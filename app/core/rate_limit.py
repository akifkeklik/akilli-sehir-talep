"""Bellek içi kayan pencere (sliding window) hız sınırlayıcı.

Neden? Giriş uç noktasına saniyede yüzlerce parola denemesi (brute force), kayıt uç noktasına
sahte hesap yağmuru veya takip kodu tahmin etme saldırıları yapılabilir.

Nasıl çalışır? Her istemci (IP) için son N saniyedeki isteklerin zaman damgaları bir kuyrukta
tutulur. Yeni istek geldiğinde pencerenin dışında kalan eski damgalar atılır; kalan sayı
limite ulaşmışsa istek 429 Too Many Requests ile reddedilir.

Sınırlama: Sayaçlar süreç belleğindedir. Birden fazla sunucu/worker çalıştırılırsa her biri
kendi sayacını tutar; o durumda sayaçlar Redis gibi ortak bir depoya taşınmalıdır.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import AppError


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


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    def hit(self, key: str) -> tuple[bool, int]:
        """İsteği kaydeder. (izin_var_mı, kaç_saniye_sonra_tekrar) döner."""
        now = self._clock()
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= now - self.window:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry_after = max(1, math.ceil(bucket[0] + self.window - now))
                return False, retry_after
            bucket.append(now)
            self._calls += 1
            if self._calls % 1000 == 0:
                self._evict_idle(now)
            return True, 0

    def _evict_idle(self, now: float) -> None:
        """Bellek sızıntısını önlemek için uzun süredir istek atmayan anahtarları siler."""
        for key in [k for k, b in self._hits.items() if not b or b[-1] <= now - self.window]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_limiters: dict[str, SlidingWindowRateLimiter] = {}


def get_limiter(name: str, spec: str) -> SlidingWindowRateLimiter:
    if name not in _limiters:
        limit, window = parse_limit(spec)
        _limiters[name] = SlidingWindowRateLimiter(limit, window)
    return _limiters[name]


def reset_all_limiters() -> None:
    for limiter in _limiters.values():
        limiter.reset()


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
            raise RateLimitError(retry_after)

    return _dependency
