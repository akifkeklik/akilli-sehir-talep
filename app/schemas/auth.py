from __future__ import annotations

import re

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import UserRole
from app.schemas.common import InputModel, ORMModel, UtcDatetime
from app.schemas.department import DepartmentOut


class RegisterRequest(InputModel):
    full_name: str = Field(min_length=3, max_length=120, examples=["Deneme Vatandaş"])
    email: EmailStr = Field(examples=["deneme@akillisehir.demo"])
    password: str = Field(min_length=8, max_length=72, examples=["GucluSifre123"])

    @field_validator("full_name")
    @classmethod
    def _name_chars(cls, value: str) -> str:
        if not re.fullmatch(r"[^\W\d_]+(?:[ '\-.][^\W\d_]+)*", value):
            raise ValueError("Ad soyad yalnızca harf, boşluk, kesme ve tire içerebilir.")
        return value

    @field_validator("password")
    @classmethod
    def _password_strength(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Parola 72 bayttan uzun olamaz.")
        if not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", value) or not re.search(r"\d", value):
            raise ValueError("Parola en az bir harf ve bir rakam içermelidir.")
        return value

    @field_validator("email")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return value.lower()


class LoginRequest(InputModel):
    # Girişte e-posta formatı zorlanmaz: kayıtlı değilse sonuç zaten 401'dir.
    email: str = Field(min_length=3, max_length=254, examples=["vatandas1@akillisehir.demo"])
    password: str = Field(min_length=1, max_length=128, examples=["Vatandas123!"])


class UserOut(ORMModel):
    id: int
    full_name: str
    email: str
    role: UserRole
    department: DepartmentOut | None = None
    created_at: UtcDatetime


class UserBrief(ORMModel):
    id: int
    full_name: str
    role: UserRole


class RefreshRequest(InputModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str
    refresh_expires_in: int
    user: UserOut
