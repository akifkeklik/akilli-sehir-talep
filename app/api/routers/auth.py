from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import AuthServiceDep, CurrentUser
from app.core.config import get_settings
from app.core.rate_limit import rate_limit
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["Kimlik Doğrulama"])
_settings = get_settings()


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Vatandaş kaydı",
    dependencies=[Depends(rate_limit("register", _settings.rate_limit_register))],
)
def register(data: RegisterRequest, service: AuthServiceDep) -> User:
    return service.register(data)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Giriş yap, JWT al",
    dependencies=[Depends(rate_limit("login", _settings.rate_limit_login))],
)
def login(data: LoginRequest, service: AuthServiceDep) -> TokenResponse:
    return service.login(data.email, data.password)


@router.get("/me", response_model=UserOut, summary="Oturumdaki kullanıcı")
def me(user: CurrentUser) -> User:
    return user
