from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.department import Department


class DepartmentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_all(self) -> list[Department]:
        return list(self._session.scalars(select(Department).order_by(Department.name)).all())

    def get_by_id(self, department_id: int) -> Department | None:
        return self._session.get(Department, department_id)

    def get_by_code(self, code: str) -> Department | None:
        return self._session.scalars(select(Department).where(Department.code == code)).first()

    def map_by_code(self) -> dict[str, Department]:
        return {d.code: d for d in self.list_all()}

    def add(self, department: Department) -> Department:
        self._session.add(department)
        self._session.flush()
        return department
