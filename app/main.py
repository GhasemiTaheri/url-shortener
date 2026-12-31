"""FastAPI application entrypoint."""

from fastapi import FastAPI
from prometheus_client import make_asgi_app

from app.application.middlewares import RequestLoggingMiddleware, VisitLoggingMiddleware
from app.infrastructure.observability import configure_logging
from app.infrastructure.sentry import init_sentry
from app.interface.api import router

configure_logging()
init_sentry()

app = FastAPI(title="URL Shortener", version="0.1.0")
app.add_middleware(VisitLoggingMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.mount("/metrics", make_asgi_app())
app.include_router(router)
