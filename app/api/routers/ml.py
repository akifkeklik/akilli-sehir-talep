from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import ClassificationServiceDep, CurrentUser
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.schemas.department import DepartmentOut
from app.schemas.ml import AlternativeOut, PredictionOut, PredictRequest

router = APIRouter(prefix="/ml", tags=["Yapay Zekâ"])


@router.post(
    "/predict",
    response_model=PredictionOut,
    summary="Metinden birim + öncelik tahmini",
    dependencies=[Depends(rate_limit("predict", get_settings().rate_limit_predict))],
)
def predict(data: PredictRequest, _user: CurrentUser, service: ClassificationServiceDep) -> PredictionOut:
    decision = service.route(data.text)
    return PredictionOut(
        department=DepartmentOut.model_validate(decision.department),
        confidence=round(decision.confidence, 4),
        low_confidence=decision.low_confidence,
        priority=decision.priority,
        priority_confidence=round(decision.priority_confidence, 4),
        priority_source=decision.priority_source,
        matched_rule=decision.matched_rule,
        alternatives=[
            AlternativeOut(department=DepartmentOut.model_validate(d), probability=round(p, 4))
            for d, p in decision.alternatives
        ],
    )
