from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.api.deps import CitizenOnly, CurrentUser, RequestServiceDep, StaffOrAdmin
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.models.enums import RequestPriority, RequestStatus
from app.models.request import CitizenRequest
from app.schemas.request import RequestCreate, RequestDetailOut, RequestOut, RequestPage, StatusUpdate, TrackOut

router = APIRouter(prefix="/requests", tags=["Talepler"])


@router.post(
    "",
    response_model=RequestOut,
    status_code=status.HTTP_201_CREATED,
    summary="Talep oluştur (otomatik birim + öncelik tahmini)",
)
def create_request(data: RequestCreate, user: CitizenOnly, service: RequestServiceDep) -> CitizenRequest:
    return service.create(user, data)


@router.get("", response_model=RequestPage, summary="Talepleri listele (rol bazlı kapsam)")
def list_requests(
    user: CurrentUser,
    service: RequestServiceDep,
    status_: Annotated[RequestStatus | None, Query(alias="status")] = None,
    priority: RequestPriority | None = None,
    department_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(min_length=2, max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RequestPage:
    return service.list(
        user,
        status=status_,
        priority=priority,
        department_id=department_id,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/track/{tracking_code}",
    response_model=TrackOut,
    summary="Takip koduyla sorgula (herkese açık)",
    dependencies=[Depends(rate_limit("track", get_settings().rate_limit_track))],
)
def track_request(
    tracking_code: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{6,32}$")],
    service: RequestServiceDep,
) -> TrackOut:
    return service.track(tracking_code)


@router.get("/{request_id}", response_model=RequestDetailOut, summary="Talep detayı + log geçmişi")
def get_request(
    request_id: Annotated[int, Path(ge=1)], user: CurrentUser, service: RequestServiceDep
) -> CitizenRequest:
    return service.get_detail(user, request_id)


@router.patch("/{request_id}/status", response_model=RequestDetailOut, summary="Durum güncelle (STAFF/ADMIN)")
def update_status(
    request_id: Annotated[int, Path(ge=1)],
    data: StatusUpdate,
    user: StaffOrAdmin,
    service: RequestServiceDep,
) -> CitizenRequest:
    return service.update_status(user, request_id, data.status, data.note)
