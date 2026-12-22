from __future__ import annotations

from pydantic import BaseModel, Field, computed_field

from app.core.config import get_settings
from app.models.enums import ALLOWED_TRANSITIONS, RequestPriority, RequestStatus
from app.schemas.auth import UserBrief
from app.schemas.common import InputModel, ORMModel, UtcDatetime
from app.schemas.department import DepartmentOut


class RequestCreate(InputModel):
    title: str = Field(min_length=5, max_length=150, examples=["Caddede su borusu patladı"])
    description: str = Field(
        min_length=10, max_length=2000, examples=["Sabahtan beri ana cadde su altında, araçlar geçemiyor."]
    )
    district: str = Field(min_length=2, max_length=60, examples=["Selçuklu"])
    neighborhood: str = Field(min_length=2, max_length=80, examples=["Yazır"])


class StatusUpdate(InputModel):
    status: RequestStatus
    note: str | None = Field(default=None, max_length=500)


class RequestLogOut(ORMModel):
    id: int
    old_status: RequestStatus | None
    new_status: RequestStatus
    note: str | None
    actor: UserBrief
    created_at: UtcDatetime


class RequestOut(ORMModel):
    id: int
    tracking_code: str
    title: str
    description: str
    district: str
    neighborhood: str
    status: RequestStatus
    priority: RequestPriority
    predicted_confidence: float
    department: DepartmentOut
    citizen: UserBrief
    created_at: UtcDatetime
    updated_at: UtcDatetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def low_confidence(self) -> bool:
        """Model emin değilse personel yönlendirmeyi kontrol etmeli."""
        return self.predicted_confidence < get_settings().low_confidence_threshold


class RequestDetailOut(RequestOut):
    logs: list[RequestLogOut]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def allowed_next_statuses(self) -> list[RequestStatus]:
        return sorted(ALLOWED_TRANSITIONS[self.status])


class RequestPage(BaseModel):
    items: list[RequestOut]
    total: int
    page: int
    page_size: int
    pages: int


class TrackTimelineItem(BaseModel):
    status: RequestStatus
    note: str | None
    at: UtcDatetime


class TrackOut(BaseModel):
    """Herkese açık takip özeti: kişisel veri içermez."""

    tracking_code: str
    title: str
    department_name: str
    status: RequestStatus
    priority: RequestPriority
    created_at: UtcDatetime
    updated_at: UtcDatetime
    timeline: list[TrackTimelineItem]
