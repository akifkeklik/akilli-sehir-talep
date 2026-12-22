"""Veritabanı bağlantısı ve oturum yönetimi."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def _build_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    connect_args: dict[str, Any] = {}
    if url.get_backend_name() == "sqlite":
        connect_args["check_same_thread"] = False
        if url.database and url.database != ":memory:":
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)

    if url.get_backend_name() == "sqlite":
        # SQLite yabancı anahtar kısıtlarını varsayılan olarak uygulamaz.
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fk(dbapi_connection: Any, _record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine: Engine = _build_engine(get_settings().database_url)
SessionLocal: sessionmaker[Session] = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: her HTTP isteği için ayrı bir oturum."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def alembic_config() -> Any:
    from alembic.config import Config

    from app.core.config import BASE_DIR

    config = Config(str(BASE_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BASE_DIR / "migrations"))
    config.attributes["configure_logger"] = False  # uygulamanın log ayarlarını bozma
    return config


def init_db() -> None:
    """Veritabanını en son migration sürümüne getirir (alembic upgrade head).

    Şema değişiklikleri `create_all` ile değil, sürümlü migration dosyalarıyla yapılır;
    böylece üretimdeki veri kaybolmadan şema güncellenebilir.
    """
    from alembic import command

    import app.models  # noqa: F401

    with engine.begin() as connection:
        config = alembic_config()
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
