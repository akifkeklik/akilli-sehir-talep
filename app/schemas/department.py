from __future__ import annotations

from app.schemas.common import ORMModel


class DepartmentOut(ORMModel):
    id: int
    name: str
    code: str
