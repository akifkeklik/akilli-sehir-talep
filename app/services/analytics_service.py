from __future__ import annotations

from app.models.enums import OPEN_STATUSES, RequestPriority, RequestStatus, UserRole
from app.models.request import CitizenRequest
from app.models.user import User
from app.repositories.department_repository import DepartmentRepository
from app.repositories.request_repository import RequestRepository
from app.schemas.analytics import AnalyticsSummary, DepartmentCount
from app.services.request_service import RequestService


class AnalyticsService:
    def __init__(self, requests: RequestRepository, departments: DepartmentRepository, threshold: float) -> None:
        self._requests = requests
        self._departments = departments
        self._threshold = threshold

    def summary(self, user: User) -> AnalyticsSummary:
        scope = RequestService.scope_for(user)

        status_counts = self._requests.count_grouped(CitizenRequest.status, scope)
        priority_counts = self._requests.count_grouped(CitizenRequest.priority, scope)
        department_counts = self._requests.count_grouped(CitizenRequest.department_id, scope)
        avg_confidence, low_count = self._requests.confidence_stats(scope, self._threshold)

        by_status = {s.value: int(status_counts.get(s, 0)) for s in RequestStatus}
        by_priority = {p.value: int(priority_counts.get(p, 0)) for p in RequestPriority}
        total = sum(by_status.values())
        resolved = by_status[RequestStatus.RESOLVED.value]
        rejected = by_status[RequestStatus.REJECTED.value]
        closed = resolved + rejected

        departments = self._departments.list_all()
        if user.role == UserRole.STAFF:
            departments = [d for d in departments if d.id == user.department_id]

        return AnalyticsSummary(
            scope="ALL" if user.role == UserRole.ADMIN else "DEPARTMENT",
            total=total,
            open_count=sum(by_status[s.value] for s in OPEN_STATUSES),
            resolved_count=resolved,
            rejected_count=rejected,
            resolution_rate=round(resolved / closed, 4) if closed else 0.0,
            average_confidence=round(avg_confidence, 4) if avg_confidence is not None else None,
            low_confidence_count=low_count,
            by_department=sorted(
                (
                    DepartmentCount(
                        department_id=d.id, code=d.code, name=d.name, count=int(department_counts.get(d.id, 0))
                    )
                    for d in departments
                ),
                key=lambda item: (-item.count, item.name),
            ),
            by_status=by_status,
            by_priority=by_priority,
        )
