"""Reusable redirect visit logging middleware."""

from starlette.background import BackgroundTask
from starlette.middleware.base import BaseHTTPMiddleware

from app.application.service import record_visit


class VisitLoggingMiddleware(BaseHTTPMiddleware):
    """Attach asynchronous visit recording to successful short URL redirects."""

    def __init__(self, app, session_factory):
        super().__init__(app)
        self.session_factory = session_factory

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        short_url = getattr(request.state, "short_url", None)
        if short_url is not None and 300 <= response.status_code < 400:
            response.background = BackgroundTask(
                record_visit,
                self.session_factory,
                short_url.id,
                request.client.host if request.client else None,
            )
        return response
