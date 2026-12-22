from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import DbSession
from app.ml import registry

router = APIRouter(tags=["Sistem"])


@router.get("/health", summary="Sağlık kontrolü")
def health(db: DbSession) -> JSONResponse:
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
    healthy = checks["database"] == "ok" and checks["model"] == "loaded"
    return JSONResponse(status_code=200 if healthy else 503, content={"status": "ok" if healthy else "degraded", **checks})
