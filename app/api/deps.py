"""Dependency Injection: FastAPI `Depends` ile katmanlar birbirine bağlanır.

Router -> Service -> Repository -> Session zinciri burada kurulur; testlerde herhangi
bir halka `app.dependency_overrides` ile değiştirilebilir.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.ml.classifier import RequestClassifier
from app.ml.registry import get_classifier
from app.models.enums import UserRole
from app.models.user import User
from app.repositories import (
    DepartmentRepository,
    RefreshTokenRepository,
    RequestLogRepository,
    RequestRepository,
    UserRepository,
)
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import AuthService
from app.services.classification_service import ClassificationService
from app.services.request_service import RequestService

DbSession = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False, description="POST /api/v1/auth/login ile alınan access token")


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Kimlik doğrulama gerekli.")
    payload = decode_access_token(credentials.credentials)
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Geçersiz kimlik doğrulama bilgisi.") from exc
    user = UserRepository(db).get_by_id(user_id)
    if user is None:
        raise UnauthorizedError("Kullanıcı bulunamadı.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole) -> Callable[[User], User]:
    """Rol bazlı yetkilendirme (RBAC). Kullanım: Depends(require_roles(UserRole.ADMIN))."""

    def _checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ForbiddenError("Bu işlem için yetkiniz yok.")
        return user

    return _checker


StaffOrAdmin = Annotated[User, Depends(require_roles(UserRole.STAFF, UserRole.ADMIN))]
CitizenOnly = Annotated[User, Depends(require_roles(UserRole.CITIZEN))]


# --- Servis fabrikaları ------------------------------------------------------
def get_auth_service(db: DbSession) -> AuthService:
    return AuthService(db, UserRepository(db), RefreshTokenRepository(db))


def get_classification_service(
    db: DbSession, classifier: Annotated[RequestClassifier, Depends(get_classifier)]
) -> ClassificationService:
    return ClassificationService(classifier, DepartmentRepository(db), get_settings().low_confidence_threshold)


def get_request_service(
    db: DbSession, classification: Annotated[ClassificationService, Depends(get_classification_service)]
) -> RequestService:
    return RequestService(db, RequestRepository(db), RequestLogRepository(db), classification)


def get_analytics_service(db: DbSession) -> AnalyticsService:
    return AnalyticsService(RequestRepository(db), DepartmentRepository(db), get_settings().low_confidence_threshold)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
ClassificationServiceDep = Annotated[ClassificationService, Depends(get_classification_service)]
RequestServiceDep = Annotated[RequestService, Depends(get_request_service)]
AnalyticsServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]
