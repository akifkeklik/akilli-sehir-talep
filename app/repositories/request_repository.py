from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.enums import RequestPriority, RequestStatus
from app.models.request import CitizenRequest, RequestLog


@dataclass(frozen=True, slots=True)
class RequestFilter:
    """Listeleme/istatistik filtreleri. Kapsam alanları (citizen_id, scope_department_id)
    servis katmanında kullanıcının rolüne göre doldurulur; istemci bunları belirleyemez."""

    status: RequestStatus | None = None
    priority: RequestPriority | None = None
    department_id: int | None = None
    search: str | None = None
    citizen_id: int | None = None
    scope_department_id: int | None = None


def escape_like(term: str) -> str:
    """LIKE joker karakterlerini (% _) kullanıcı girdisinde etkisizleştirir."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class RequestRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # --- Yazma ---------------------------------------------------------------
    def add(self, request: CitizenRequest) -> CitizenRequest:
        self._session.add(request)
        self._session.flush()
        return request

    # --- Tekil okuma ---------------------------------------------------------
    def get_by_id(self, request_id: int, *, with_logs: bool = False, for_update: bool = False) -> CitizenRequest | None:
        stmt = select(CitizenRequest).where(CitizenRequest.id == request_id)
        if with_logs:
            stmt = stmt.options(selectinload(CitizenRequest.logs).joinedload(RequestLog.actor))
        if for_update:
            # PostgreSQL'de satır kilidi: eşzamanlı iki durum güncellemesi birbirini ezemez.
            # (SQLite bu ifadeyi yok sayar; zaten yazmaları sıraya koyar.)
            stmt = stmt.with_for_update(of=CitizenRequest)
        return self._session.scalars(stmt).unique().first()

    def get_by_tracking_code(self, tracking_code: str) -> CitizenRequest | None:
        stmt = (
            select(CitizenRequest)
            .where(CitizenRequest.tracking_code == tracking_code)
            .options(selectinload(CitizenRequest.logs))
        )
        return self._session.scalars(stmt).unique().first()

    def tracking_code_exists(self, tracking_code: str) -> bool:
        stmt = select(CitizenRequest.id).where(CitizenRequest.tracking_code == tracking_code)
        return self._session.scalar(stmt) is not None

    def has_any(self) -> bool:
        return self._session.scalar(select(CitizenRequest.id).limit(1)) is not None

    # --- Listeleme -----------------------------------------------------------
    def search(self, filters: RequestFilter, *, offset: int, limit: int) -> tuple[list[CitizenRequest], int]:
        conditions = self._conditions(filters)
        total = self._session.scalar(select(func.count(CitizenRequest.id)).where(*conditions)) or 0
        stmt = (
            select(CitizenRequest)
            .where(*conditions)
            .order_by(CitizenRequest.created_at.desc(), CitizenRequest.id.desc())
            .offset(offset)
            .limit(limit)
        )
        items = list(self._session.scalars(stmt).unique().all())
        return items, int(total)

    # --- İstatistik ----------------------------------------------------------
    def count_grouped(self, column: Any, filters: RequestFilter) -> dict[Any, int]:
        stmt = select(column, func.count(CitizenRequest.id)).where(*self._conditions(filters)).group_by(column)
        return {key: int(count) for key, count in self._session.execute(stmt).all()}

    def confidence_stats(self, filters: RequestFilter, threshold: float) -> tuple[float | None, int]:
        conditions = self._conditions(filters)
        avg = self._session.scalar(select(func.avg(CitizenRequest.predicted_confidence)).where(*conditions))
        low = self._session.scalar(
            select(func.count(CitizenRequest.id)).where(*conditions, CitizenRequest.predicted_confidence < threshold)
        )
        return (float(avg) if avg is not None else None), int(low or 0)

    @staticmethod
    def _conditions(f: RequestFilter) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = []
        if f.citizen_id is not None:
            conditions.append(CitizenRequest.citizen_id == f.citizen_id)
        if f.scope_department_id is not None:
            conditions.append(CitizenRequest.department_id == f.scope_department_id)
        if f.status is not None:
            conditions.append(CitizenRequest.status == f.status)
        if f.priority is not None:
            conditions.append(CitizenRequest.priority == f.priority)
        if f.department_id is not None:
            conditions.append(CitizenRequest.department_id == f.department_id)
        if f.search:
            pattern = f"%{escape_like(f.search.strip())}%"
            conditions.append(
                or_(
                    CitizenRequest.title.ilike(pattern, escape="\\"),
                    CitizenRequest.description.ilike(pattern, escape="\\"),
                    CitizenRequest.tracking_code.ilike(pattern, escape="\\"),
                    CitizenRequest.neighborhood.ilike(pattern, escape="\\"),
                )
            )
        return conditions
