from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict


def _ensure_utc(value: datetime) -> datetime:
    # SQLite saat dilimini saklamaz; okunan değerler UTC kabul edilip işaretlenir.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


UtcDatetime = Annotated[datetime, AfterValidator(_ensure_utc)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class InputModel(BaseModel):
    """İstemciden gelen gövdeler: bilinmeyen alanlar reddedilir (mass-assignment koruması)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
