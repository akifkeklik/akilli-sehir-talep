"""Uygulama ayarları.

Tüm hassas değerler (JWT anahtarı, veritabanı bağlantısı) ortam değişkenlerinden
veya proje kökündeki `.env` dosyasından okunur. Koda gizli bilgi yazılmaz.
"""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR: Path = Path(__file__).resolve().parents[2]

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AkilliSehirTalep"
    environment: str = Field(default="development", pattern="^(development|test|production)$")
    log_level: str = "INFO"
    # text: geliştirmede okunaklı satırlar; json: üretimde log toplama araçları (ELK, Loki) için.
    log_format: str = Field(default="text", pattern="^(text|json)$")

    # Varsayılan: SQLite. PostgreSQL için örnek:
    # postgresql+psycopg2://kullanici:sifre@localhost:5432/akillisehir
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'akillisehir.db').as_posix()}"

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    # Access token kısa ömürlüdür; süresi dolunca refresh token ile yenisi alınır.
    access_token_expire_minutes: int = Field(default=15, ge=5, le=24 * 60)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    bcrypt_rounds: int = Field(default=12, ge=4, le=15)

    # Virgülle ayrılmış liste: "http://localhost:8000,http://127.0.0.1:8000"
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    ml_model_path: Path = BASE_DIR / "app" / "ml" / "artifacts" / "request_classifier.joblib"
    low_confidence_threshold: float = Field(default=0.40, ge=0.0, le=1.0)

    seed_on_startup: bool = False

    # Hız sınırları: "istek/saniye" biçiminde, istemci IP'si başına.
    rate_limit_enabled: bool = True
    rate_limit_login: str = "10/60"
    rate_limit_register: str = "5/3600"
    rate_limit_track: str = "30/60"
    rate_limit_predict: str = "60/60"
    rate_limit_refresh: str = "30/60"
    # Sadece güvenilir bir reverse proxy (nginx vb.) arkasındaysa true yapın.
    trust_proxy_headers: bool = False
    # Boşsa sayaçlar bellekte tutulur. Çoklu sunucuda ortak sayaç için: redis://localhost:6379/0
    redis_url: str = ""

    # İzleme: Prometheus formatında /metrics. Token tanımlıysa "Authorization: Bearer <token>" ister.
    metrics_enabled: bool = True
    metrics_token: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @model_validator(mode="after")
    def _validate_secret(self) -> Settings:
        if not self.jwt_secret_key:
            if self.environment == "production":
                raise ValueError("JWT_SECRET_KEY production ortamında zorunludur.")
            # Geliştirme kolaylığı: her açılışta rastgele anahtar üretilir.
            # Sonuç: sunucu yeniden başlayınca eski token'lar geçersiz olur.
            self.jwt_secret_key = secrets.token_urlsafe(48)
            logger.warning(
                "JWT_SECRET_KEY tanımlı değil; geçici rastgele anahtar üretildi. "
                ".env dosyasında kalıcı bir değer tanımlayın."
            )
        elif self.environment == "production" and len(self.jwt_secret_key) < 32:
            raise ValueError("JWT_SECRET_KEY en az 32 karakter olmalıdır.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
