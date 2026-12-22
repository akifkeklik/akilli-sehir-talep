from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import AnalyticsServiceDep, StaffOrAdmin
from app.schemas.analytics import AnalyticsSummary

router = APIRouter(prefix="/analytics", tags=["Analitik"])


@router.get("/summary", response_model=AnalyticsSummary, summary="Birim, durum ve öncelik bazlı özet")
def summary(user: StaffOrAdmin, service: AnalyticsServiceDep) -> AnalyticsSummary:
    return service.summary(user)
