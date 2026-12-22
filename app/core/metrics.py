"""Prometheus metrikleri.

/metrics adresi bu sayaçları Prometheus'un okuyacağı metin formatında yayınlar.
Grafana gibi bir araç bunlardan grafik ve alarm üretir; örneğin "son 5 dakikada
başarısız giriş sayısı 100'ü geçtiyse haber ver".

Etiket (label) değerleri bilinçli olarak sınırlı tutulur: yol olarak gerçek URL değil
route şablonu (/api/v1/requests/{request_id}) yazılır. Aksi halde her talep ID'si yeni bir
zaman serisi açar ve Prometheus belleği şişer (cardinality explosion).
"""

from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "İşlenen HTTP istekleri",
    ["method", "route", "status"],
)

HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP istek süresi (saniye)",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

AUTH_EVENTS = Counter(
    "akillisehir_auth_events_total",
    "Kimlik doğrulama olayları",
    ["event"],  # login_success, login_failed, refresh, refresh_reuse_detected, logout
)

RATE_LIMITED = Counter(
    "akillisehir_rate_limited_total",
    "Hız sınırına takılan istekler",
    ["limiter"],
)

REQUESTS_CREATED = Counter(
    "akillisehir_citizen_requests_created_total",
    "Oluşturulan vatandaş talepleri",
    ["department", "priority"],
)
