from __future__ import annotations

from pydantic import BaseModel


class DepartmentCount(BaseModel):
    department_id: int
    code: str
    name: str
    count: int


class AnalyticsSummary(BaseModel):
    scope: str  # "ALL" | "DEPARTMENT"
    total: int
    open_count: int
    resolved_count: int
    rejected_count: int
    resolution_rate: float
    average_confidence: float | None
    low_confidence_count: int
    by_department: list[DepartmentCount]
    by_status: dict[str, int]
    by_priority: dict[str, int]
