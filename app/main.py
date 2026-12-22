"""AkilliSehirTalep — uygulama giriş noktası."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routers import analytics, auth, departments, health, ml, requests
from app.core.config import BASE_DIR, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.middleware import SecurityHeadersMiddleware
from app.db.session import SessionLocal, init_db
from app.ml.registry import init_classifier

FRONTEND_DIR = BASE_DIR / "frontend"
API_PREFIX = "/api/v1"

logger = logging.getLogger("akillisehir")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    init_db()
    classifier = init_classifier(settings.ml_model_path)
    if settings.seed_on_startup:
        from app.db.seed import seed_all

        with SessionLocal() as session:
            seed_all(session, classifier)
    logger.info("Uygulama hazır (%s)", settings.environment)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = FastAPI(
        title="AkilliSehirTalep API",
        version="1.0.0",
        description=(
            "Belediye vatandaş talep yönetimi ve akıllı birim yönlendirme sistemi. "
            "Bağımsız bir eğitim/portföy projesidir."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,  # token Authorization başlığında taşınır, cookie yok
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    register_exception_handlers(app)

    for module in (auth, departments, requests, ml, analytics):
        app.include_router(module.router, prefix=API_PREFIX)
    app.include_router(health.router)

    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def citizen_page() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/panel", include_in_schema=False)
    def panel_page() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "panel.html")

    return app


app = create_app()
