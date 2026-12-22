from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.models.department import Department
from app.models.enums import RequestPriority, RequestStatus
from app.models.user import User


class CitizenRequest(Base):
    """Vatandaş talebi. Tablo adı: requests."""

    __tablename__ = "requests"
    __table_args__ = (
        Index("ix_requests_department_status", "department_id", "status"),
        CheckConstraint(
            "predicted_confidence >= 0 AND predicted_confidence <= 1",
            name="ck_requests_confidence_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tracking_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    citizen_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    district: Mapped[str] = mapped_column(String(60))
    neighborhood: Mapped[str] = mapped_column(String(80))
    status: Mapped[RequestStatus] = mapped_column(
        Enum(RequestStatus, native_enum=False, length=20, validate_strings=True),
        default=RequestStatus.NEW,
        index=True,
    )
    priority: Mapped[RequestPriority] = mapped_column(
        Enum(RequestPriority, native_enum=False, length=20, validate_strings=True),
        default=RequestPriority.MEDIUM,
        index=True,
    )
    predicted_confidence: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    citizen: Mapped[User] = relationship(lazy="joined", foreign_keys=[citizen_id])
    department: Mapped[Department] = relationship(lazy="joined")
    logs: Mapped[list[RequestLog]] = relationship(
        back_populates="request",
        order_by=lambda: [RequestLog.created_at, RequestLog.id],
        cascade="all, delete-orphan",
        lazy="select",
    )

    def __repr__(self) -> str:
        return f"<CitizenRequest {self.tracking_code} {self.status}>"


class RequestLog(Base):
    """Her durum değişikliğinin değiştirilemez denetim kaydı (audit trail)."""

    __tablename__ = "request_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id", ondelete="CASCADE"), index=True)
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # İlk kayıtta (talep oluşturma) eski durum yoktur.
    old_status: Mapped[RequestStatus | None] = mapped_column(
        Enum(RequestStatus, native_enum=False, length=20, validate_strings=True), nullable=True
    )
    new_status: Mapped[RequestStatus] = mapped_column(
        Enum(RequestStatus, native_enum=False, length=20, validate_strings=True)
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    request: Mapped[CitizenRequest] = relationship(back_populates="logs")
    actor: Mapped[User] = relationship(lazy="joined", foreign_keys=[changed_by])
