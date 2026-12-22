from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.request import RequestLog


class RequestLogRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, log: RequestLog) -> RequestLog:
        self._session.add(log)
        self._session.flush()
        return log

    def list_for_request(self, request_id: int) -> list[RequestLog]:
        stmt = (
            select(RequestLog)
            .where(RequestLog.request_id == request_id)
            .order_by(RequestLog.created_at, RequestLog.id)
        )
        return list(self._session.scalars(stmt).all())
