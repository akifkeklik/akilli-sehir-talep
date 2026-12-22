from __future__ import annotations

import logging
import math
import secrets
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ForbiddenError, NotFoundError
from app.core.metrics import REQUESTS_CREATED
from app.db.base import utcnow
from app.models.enums import ALLOWED_TRANSITIONS, RequestPriority, RequestStatus, UserRole
from app.models.request import CitizenRequest, RequestLog
from app.models.user import User
from app.repositories.request_log_repository import RequestLogRepository
from app.repositories.request_repository import RequestFilter, RequestRepository
from app.schemas.request import RequestCreate, RequestPage, RequestOut, TrackOut, TrackTimelineItem
from app.services.classification_service import ClassificationService

# Karışabilecek karakterler (0/O, 1/I) çıkarıldı: telefonda okunması kolay.
logger = logging.getLogger(__name__)

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

STATUS_LABELS: dict[RequestStatus, str] = {
    RequestStatus.NEW: "Yeni",
    RequestStatus.IN_PROGRESS: "İşlemde",
    RequestStatus.RESOLVED: "Çözüldü",
    RequestStatus.REJECTED: "Reddedildi",
}


def generate_tracking_code(now: datetime | None = None) -> str:
    """Ör. AST-2612-7K3P9Q (yıl-ay + 6 rastgele karakter, ~10^9 olasılık)."""
    stamp = (now or utcnow()).strftime("%y%m")
    suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
    return f"AST-{stamp}-{suffix}"


class RequestService:
    def __init__(
        self,
        session: Session,
        requests: RequestRepository,
        logs: RequestLogRepository,
        classification: ClassificationService,
    ) -> None:
        self._session = session
        self._requests = requests
        self._logs = logs
        self._classification = classification

    # --- Oluşturma -----------------------------------------------------------
    def create(self, citizen: User, data: RequestCreate) -> CitizenRequest:
        decision = self._classification.route(f"{data.title}. {data.description}")
        try:
            request = CitizenRequest(
                tracking_code=self._unique_tracking_code(),
                citizen_id=citizen.id,
                department_id=decision.department.id,
                title=data.title,
                description=data.description,
                district=data.district,
                neighborhood=data.neighborhood,
                status=RequestStatus.NEW,
                priority=decision.priority,
                predicted_confidence=round(decision.confidence, 4),
            )
            self._requests.add(request)
            note = (
                f"Talep oluşturuldu. Otomatik yönlendirme: {decision.department.name} "
                f"(%{decision.confidence * 100:.0f} güven), öncelik: {decision.priority.value}"
            )
            if decision.matched_rule:
                note += f" (güvenlik kuralı: {decision.matched_rule})"
            self._logs.add(
                RequestLog(
                    request_id=request.id,
                    changed_by=citizen.id,
                    old_status=None,
                    new_status=RequestStatus.NEW,
                    note=note,
                )
            )
            self._session.commit()  # talep + ilk log tek transaction
        except Exception:
            self._session.rollback()
            raise
        REQUESTS_CREATED.labels(department=decision.department.code, priority=decision.priority.value).inc()
        # Kişisel veri (başlık, açıklama, adres) loga yazılmaz; yalnızca takip için gereken alanlar.
        logger.info(
            "Talep oluşturuldu",
            extra={
                "tracking_code": request.tracking_code,
                "department": decision.department.code,
                "priority": decision.priority.value,
                "confidence": round(decision.confidence, 2),
            },
        )
        return request

    def _unique_tracking_code(self) -> str:
        for _ in range(10):
            code = generate_tracking_code()
            if not self._requests.tracking_code_exists(code):
                return code
        raise RuntimeError("Benzersiz takip kodu üretilemedi.")

    # --- Okuma ---------------------------------------------------------------
    def list(
        self,
        user: User,
        *,
        status: RequestStatus | None,
        priority: RequestPriority | None,
        department_id: int | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> RequestPage:
        filters = self._scoped_filter(
            user, status=status, priority=priority, department_id=department_id, search=search
        )
        items, total = self._requests.search(filters, offset=(page - 1) * page_size, limit=page_size)
        return RequestPage(
            items=[RequestOut.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
            pages=math.ceil(total / page_size) if total else 0,
        )

    def get_detail(self, user: User, request_id: int) -> CitizenRequest:
        request = self._requests.get_by_id(request_id, with_logs=True)
        if request is None:
            raise NotFoundError("Talep bulunamadı.")
        self._ensure_can_view(user, request)
        return request

    def track(self, tracking_code: str) -> TrackOut:
        request = self._requests.get_by_tracking_code(tracking_code.upper())
        if request is None:
            raise NotFoundError("Bu takip koduyla bir talep bulunamadı.")
        return TrackOut(
            tracking_code=request.tracking_code,
            title=request.title,
            department_name=request.department.name,
            status=request.status,
            priority=request.priority,
            created_at=request.created_at,
            updated_at=request.updated_at,
            timeline=[
                TrackTimelineItem(status=log.new_status, note=log.note, at=log.created_at) for log in request.logs
            ],
        )

    # --- Durum güncelleme (ACID) --------------------------------------------
    def update_status(self, actor: User, request_id: int, new_status: RequestStatus, note: str | None) -> CitizenRequest:
        """Durum değişikliği ve log kaydı tek transaction'da yapılır.
        Herhangi bir adım hata verirse ikisi birden geri alınır (rollback)."""
        try:
            request = self._requests.get_by_id(request_id, for_update=True)
            if request is None:
                raise NotFoundError("Talep bulunamadı.")
            self._ensure_can_manage(actor, request)

            old_status = request.status
            if new_status == old_status:
                raise BusinessRuleError("Talep zaten bu durumda.")
            allowed = ALLOWED_TRANSITIONS[old_status]
            if new_status not in allowed:
                raise BusinessRuleError(
                    f"'{STATUS_LABELS[old_status]}' durumundan '{STATUS_LABELS[new_status]}' durumuna geçilemez.",
                    details={"current": old_status.value, "allowed": sorted(s.value for s in allowed)},
                )
            if new_status == RequestStatus.REJECTED and not (note and note.strip()):
                raise BusinessRuleError("Reddetme işleminde vatandaşa iletilecek bir açıklama zorunludur.")

            request.status = new_status
            request.updated_at = utcnow()
            self._logs.add(
                RequestLog(
                    request_id=request.id,
                    changed_by=actor.id,
                    old_status=old_status,
                    new_status=new_status,
                    note=note.strip() if note else None,
                )
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return self.get_detail(actor, request_id)

    # --- Yetki kontrolleri ---------------------------------------------------
    @staticmethod
    def _ensure_can_view(user: User, request: CitizenRequest) -> None:
        if user.role == UserRole.ADMIN:
            return
        if user.role == UserRole.STAFF:
            if request.department_id != user.department_id:
                raise ForbiddenError("Bu talep sizin biriminize ait değil.")
            return
        # Vatandaş: başkasının talebinin var olup olmadığını bile öğrenemez (IDOR koruması).
        if request.citizen_id != user.id:
            raise NotFoundError("Talep bulunamadı.")

    @staticmethod
    def _ensure_can_manage(user: User, request: CitizenRequest) -> None:
        if user.role == UserRole.ADMIN:
            return
        if user.role == UserRole.STAFF and request.department_id == user.department_id:
            return
        raise ForbiddenError("Bu talebin durumunu güncelleme yetkiniz yok.")

    @staticmethod
    def _scoped_filter(
        user: User,
        *,
        status: RequestStatus | None = None,
        priority: RequestPriority | None = None,
        department_id: int | None = None,
        search: str | None = None,
    ) -> RequestFilter:
        citizen_id: int | None = None
        scope_department_id: int | None = None
        if user.role == UserRole.CITIZEN:
            citizen_id = user.id
        elif user.role == UserRole.STAFF:
            # Birimi olmayan personel hiçbir talebi görmez.
            scope_department_id = user.department_id if user.department_id is not None else -1
        return RequestFilter(
            status=status,
            priority=priority,
            department_id=department_id,
            search=search,
            citizen_id=citizen_id,
            scope_department_id=scope_department_id,
        )

    @classmethod
    def scope_for(cls, user: User) -> RequestFilter:
        return cls._scoped_filter(user)
