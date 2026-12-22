from __future__ import annotations

from dataclasses import dataclass

from app.ml.classifier import RequestClassifier
from app.models.department import Department
from app.models.enums import RequestPriority
from app.repositories.department_repository import DepartmentRepository


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    department: Department
    confidence: float
    low_confidence: bool
    priority: RequestPriority
    priority_confidence: float
    priority_source: str
    matched_rule: str | None
    alternatives: list[tuple[Department, float]]


class ClassificationService:
    """ML çıktısını (birim kodu) veritabanındaki birim kaydına eşler."""

    def __init__(self, classifier: RequestClassifier, departments: DepartmentRepository, threshold: float) -> None:
        self._classifier = classifier
        self._departments = departments
        self._threshold = threshold

    def route(self, text: str) -> RoutingDecision:
        prediction = self._classifier.predict(text)
        by_code = self._departments.map_by_code()
        department = by_code.get(prediction.department_code)
        if department is None:
            raise RuntimeError(f"Model birimi veritabanında yok: {prediction.department_code}")
        return RoutingDecision(
            department=department,
            confidence=prediction.confidence,
            low_confidence=prediction.confidence < self._threshold,
            priority=prediction.priority,
            priority_confidence=prediction.priority_confidence,
            priority_source=prediction.priority_source,
            matched_rule=prediction.matched_rule,
            alternatives=[(by_code[code], p) for code, p in prediction.alternatives if code in by_code],
        )
