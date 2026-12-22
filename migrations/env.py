"""Alembic ortamı.

Bağlantı adresi alembic.ini'den DEĞİL, uygulama ayarlarından (.env / ortam değişkeni)
okunur; böylece gizli bilgi dosyaya yazılmaz ve uygulama ile migration aynı veritabanını kullanır.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, engine_from_config, pool

import app.models  # noqa: F401  (modelleri metadata'ya kaydeder)
from app.core.config import get_settings
from app.db.base import Base

config = context.config

# Uygulama içinden çağrıldığında (configure_logger=False) uygulamanın log ayarları korunur.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata
database_url: str = config.attributes.get("database_url") or get_settings().database_url


def _configure(**kwargs: object) -> None:
    context.configure(
        target_metadata=target_metadata,
        compare_type=True,
        # SQLite ALTER TABLE desteği sınırlıdır; batch modu tabloyu kopyalayarak değiştirir.
        render_as_batch=database_url.startswith("sqlite"),
        **kwargs,
    )


def run_migrations_offline() -> None:
    """SQL çıktısı üretir (alembic upgrade head --sql)."""
    _configure(url=database_url, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def _run_with_connection(connection: Connection) -> None:
    _configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    existing: Connection | None = config.attributes.get("connection")
    if existing is not None:
        _run_with_connection(existing)
        return
    connectable = engine_from_config(
        {"sqlalchemy.url": database_url}, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        _run_with_connection(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
