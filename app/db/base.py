from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Tüm ORM modellerinin temel sınıfı."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
