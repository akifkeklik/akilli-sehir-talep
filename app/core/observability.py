"""İstek kimliği, erişim logu ve Prometheus metrikleri (saf ASGI middleware)."""

from __future__ import annotations

import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.routing import Mount
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import request_id_var
from app.core.metrics import HTTP_LATENCY, HTTP_REQUESTS

access_logger = logging.getLogger("akillisehir.access")

# Dışarıdan gelen kimlik yalnızca bu biçimdeyse kabul edilir (log enjeksiyonuna karşı).
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_PARAM = re.compile(r"\{(\w+)(?::\w+)?\}")
_UNMATCHED = "unmatched"  # 404 tarayıcı/bot istekleri tek etikette toplanır
_SKIP_ACCESS_LOG = ("/static/", "/metrics", "/health")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = _header(scope, b"x-request-id")
        request_id = incoming if incoming and _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        request_id_var.set(request_id)
        status_code = 500
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message).setdefault("X-Request-ID", request_id)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.perf_counter() - start
            method: str = scope["method"]
            path: str = scope.get("path", "")
            route = _route_template(scope)
            HTTP_REQUESTS.labels(method=method, route=route, status=str(status_code)).inc()
            HTTP_LATENCY.labels(method=method, route=route).observe(duration)
            if not path.startswith(_SKIP_ACCESS_LOG):
                access_logger.log(
                    logging.WARNING if status_code >= 500 else logging.INFO,
                    "%s %s %s",
                    method,
                    path,
                    status_code,
                    extra={"method": method, "route": route, "status": status_code, "duration_ms": round(duration * 1000, 1)},
                )


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return None


def _route_template(scope: Scope) -> str:
    """Gerçek URL yerine şablon: /api/v1/requests/42 -> /api/v1/requests/{request_id}.

    Router'a eklenen önek (/api/v1) route nesnesinde bulunmadığı için gerçek yoldan geri kazanılır:
    şablon parametrelerle doldurulur, gerçek yolun sonuyla eşleşen kısım çıkarılınca önek kalır.
    """
    route = scope.get("route")
    template = getattr(route, "path", None)
    if not isinstance(template, str) or not template:
        return _UNMATCHED
    if isinstance(route, Mount):
        return template + "/{path}"
    path: str = scope.get("path", "")
    params = scope.get("path_params") or {}
    rendered = _PARAM.sub(lambda m: str(params.get(m.group(1), m.group(0))), template)
    if path.endswith(rendered):
        return path[: len(path) - len(rendered)] + template
    return template
