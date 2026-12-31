"""FastAPI application entrypoint."""

from fastapi import FastAPI

from app.application.analytics import VisitLoggingMiddleware
from app.interface.api import router
from app.infrastructure.database import SessionFactory

app = FastAPI(title="URL Shortener", version="0.1.0")
app.add_middleware(VisitLoggingMiddleware, session_factory=SessionFactory)
app.include_router(router)
