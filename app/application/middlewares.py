"""HTTP middleware for request logging and redirect analytics."""

from __future__ import annotations

import logging
import time
from uuid import uuid4

import sentry_sdk
from starlette.background import BackgroundTask
from starlette.middleware.base import BaseHTTPMiddleware

from app.application.service import publish_visit_event
from app.infrastructure.metrics import (
    HTTP_IN_FLIGHT,
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS,
)
from app.infrastructure.observability import REQUEST_ID_HEADER, request_id_context


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Attach request IDs and emit one structured access log per request."""

    async def dispatch(self, request, call_next):
        supplied_id = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = supplied_id[:128] if supplied_id else uuid4().hex
        started = time.perf_counter()
        HTTP_IN_FLIGHT.inc()

        with request_id_context(request_id):
            sentry_sdk.set_tag("request_id", request_id)
            try:
                response = await call_next(request)
            except Exception as error:
                duration_ms = round((time.perf_counter() - started) * 1000, 3)
                route = getattr(
                    getattr(request, "scope", {}).get("route"),
                    "path",
                    request.url.path,
                )
                HTTP_REQUESTS.labels(request.method, route, "500").inc()
                HTTP_REQUEST_DURATION.labels(request.method, route).observe(
                    time.perf_counter() - started
                )
                logging.getLogger("http.request").exception(
                    "request failed",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": 500,
                        "duration_ms": duration_ms,
                        "error_type": type(error).__name__,
                    },
                )
                raise
            else:
                duration_ms = round((time.perf_counter() - started) * 1000, 3)
                route = getattr(
                    getattr(request, "scope", {}).get("route"),
                    "path",
                    request.url.path,
                )
                HTTP_REQUESTS.labels(
                    request.method, route, str(response.status_code)
                ).inc()
                HTTP_REQUEST_DURATION.labels(request.method, route).observe(
                    time.perf_counter() - started
                )
                level = logging.ERROR if response.status_code >= 500 else logging.INFO
                logging.getLogger("http.request").log(
                    level,
                    "request completed",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "duration_ms": duration_ms,
                    },
                )
                response.headers[REQUEST_ID_HEADER] = request_id
                return response
            finally:
                HTTP_IN_FLIGHT.dec()


class VisitLoggingMiddleware(BaseHTTPMiddleware):
    """Publish successful redirect visits after the response is prepared."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        short_url = getattr(request.state, "short_url", None)
        if short_url is not None and 300 <= response.status_code < 400:
            response.background = BackgroundTask(
                publish_visit_event,
                short_url.id,
                request.client.host if request.client else None,
                short_url.short_code,
            )
        return response
