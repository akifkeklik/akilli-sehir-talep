from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.enums import RequestPriority
from app.schemas.common import InputModel
from app.schemas.department import DepartmentOut


class PredictRequest(InputModel):
    text: str = Field(min_length=10, max_length=2000, examples=["Sokağımızda su borusu patladı"])


class AlternativeOut(BaseModel):
    department: DepartmentOut
    probability: float


class PredictionOut(BaseModel):
    department: DepartmentOut
    confidence: float
    low_confidence: bool
    priority: RequestPriority
    priority_confidence: float
    priority_source: str = Field(description="'model' veya 'rule' (güvenlik kuralı önceliği yükseltti)")
    matched_rule: str | None
    alternatives: list[AlternativeOut]
