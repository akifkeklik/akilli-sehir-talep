from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import DbSession
from app.models.department import Department
from app.repositories.department_repository import DepartmentRepository
from app.schemas.department import DepartmentOut

router = APIRouter(prefix="/departments", tags=["Birimler"])


@router.get("", response_model=list[DepartmentOut], summary="Belediye birimleri")
def list_departments(db: DbSession) -> list[Department]:
    return DepartmentRepository(db).list_all()
