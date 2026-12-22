"""Alan (domain) sabitleri: roller, durumlar, öncelikler ve durum geçiş kuralları."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    CITIZEN = "CITIZEN"
    STAFF = "STAFF"
    ADMIN = "ADMIN"


class RequestStatus(StrEnum):
    NEW = "NEW"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"


class RequestPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


PRIORITY_ORDER: dict[RequestPriority, int] = {
    RequestPriority.LOW: 0,
    RequestPriority.MEDIUM: 1,
    RequestPriority.HIGH: 2,
    RequestPriority.URGENT: 3,
}

# İzin verilen durum geçişleri (basit bir durum makinesi).
# RESOLVED ve REJECTED son durumlardır.
ALLOWED_TRANSITIONS: dict[RequestStatus, frozenset[RequestStatus]] = {
    RequestStatus.NEW: frozenset({RequestStatus.IN_PROGRESS, RequestStatus.REJECTED}),
    RequestStatus.IN_PROGRESS: frozenset({RequestStatus.RESOLVED, RequestStatus.REJECTED}),
    RequestStatus.RESOLVED: frozenset(),
    RequestStatus.REJECTED: frozenset(),
}

OPEN_STATUSES: frozenset[RequestStatus] = frozenset({RequestStatus.NEW, RequestStatus.IN_PROGRESS})
