"""Alembic migration'larının ORM modelleriyle birebir aynı şemayı ürettiğini doğrular.

Biri modele kolon ekleyip migration yazmayı unutursa bu test kırılır.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import alembic_config


def _upgraded_engine(tmp_path: Path):  # type: ignore[no-untyped-def]
    url = f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}"
    engine = create_engine(url)
    with engine.begin() as connection:
        config = alembic_config()
        config.attributes["connection"] = connection
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
    return engine, url


def test_upgrade_creates_all_tables(tmp_path: Path) -> None:
    engine, _ = _upgraded_engine(tmp_path)
    tables = set(inspect(engine).get_table_names())
    assert {"users", "departments", "requests", "request_logs", "refresh_tokens", "alembic_version"} <= tables
    engine.dispose()


def test_migrations_match_models(tmp_path: Path) -> None:
    engine, _ = _upgraded_engine(tmp_path)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        diff = compare_metadata(context, Base.metadata)
    engine.dispose()
    assert diff == [], f"Modeller ile migration'lar uyumsuz: {diff}"


def test_downgrade_to_base_and_back(tmp_path: Path) -> None:
    engine, url = _upgraded_engine(tmp_path)
    with engine.begin() as connection:
        config = alembic_config()
        config.attributes["connection"] = connection
        config.attributes["database_url"] = url
        command.downgrade(config, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    engine.dispose()
