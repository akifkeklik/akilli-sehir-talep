from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app.api.deps import DbSession
from app.core.config import get_settings
from app.core.exceptions import NotFoundError, UnauthorizedError
from app.core.rate_limit import RedisBackend, shared_backend
from app.ml import registry

router = APIRouter(tags=["Sistem"])


@router.get("/health/live", summary="Canlılık: süreç ayakta mı?")
def live() -> dict[str, str]:
    """Bağımlılıklara bakmaz. Başarısızsa orkestratör (Docker, Kubernetes) süreci yeniden başlatır."""
    return {"status": "ok"}


@router.get("/health", summary="Hazırlık: veritabanı ve model hazır mı?")
def health(db: DbSession) -> JSONResponse:
    """Başarısızsa (503) yük dengeleyici bu sunucuya trafik göndermez."""
    checks: dict[str, Any] = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    classifier = registry.loaded_classifier()
    checks["model"] = "loaded" if classifier is not None else "not_loaded"
    if classifier is not None:
        checks["model_trained_at"] = classifier.metadata.get("trained_at")
    backend = shared_backend()
    if isinstance(backend, RedisBackend):
        # Redis kapalıysa hız sınırı belleğe düşer; servis çalışmaya devam ettiği için 503 değil.
        checks["rate_limit_store"] = "redis" if backend.ping() else "redis_unavailable_memory_fallback"
    else:
        checks["rate_limit_store"] = "memory"
    healthy = checks["database"] == "ok" and checks["model"] == "loaded"
    return JSONResponse(status_code=200 if healthy else 503, content={"status": "ok" if healthy else "degraded", **checks})


@router.get("/metrics", include_in_schema=False)
def metrics(request: Request) -> Response:
    """Prometheus formatında metrikler. METRICS_TOKEN tanımlıysa Bearer token ister."""
    settings = get_settings()
    if not settings.metrics_enabled:
        raise NotFoundError("İstenen kaynak bulunamadı.")
    if settings.metrics_token:
        supplied = request.headers.get("authorization", "")
        # Sabit süreli karşılaştırma: token karakter karakter tahmin edilemez.
        if not secrets.compare_digest(supplied, f"Bearer {settings.metrics_token}"):
            raise UnauthorizedError("Metrikler için geçerli token gerekli.")
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
