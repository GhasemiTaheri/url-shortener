import asyncio
import json
import logging
from types import SimpleNamespace

from starlette.responses import Response

from app.application.middlewares import RequestLoggingMiddleware, VisitLoggingMiddleware
from app.infrastructure.observability import JsonFormatter


def test_json_formatter_includes_structured_fields():
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request completed",
        args=(),
        exc_info=None,
    )
    record.request_id = "request-123"
    record.status_code = 200
    record.duration_ms = 12.5

    payload = json.loads(JsonFormatter().format(record))

    assert payload["message"] == "request completed"
    assert payload["service"] == "url-shortener"
    assert payload["environment"] == "development"
    assert payload["request_id"] == "request-123"
    assert payload["status_code"] == 200
    assert payload["duration_ms"] == 12.5


def test_request_logging_middleware_propagates_request_id():
    middleware = RequestLoggingMiddleware(lambda scope, receive, send: None)
    request = SimpleNamespace(
        headers={"X-Request-ID": "request-456"},
        method="GET",
        url=SimpleNamespace(path="/health"),
    )

    async def call_next(_request):
        return Response(status_code=200)

    response = asyncio.run(middleware.dispatch(request, call_next))

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "request-456"


def test_request_logging_middleware_generates_request_id():
    middleware = RequestLoggingMiddleware(lambda scope, receive, send: None)
    request = SimpleNamespace(
        headers={},
        method="GET",
        url=SimpleNamespace(path="/health"),
    )

    async def call_next(_request):
        return Response(status_code=200)

    response = asyncio.run(middleware.dispatch(request, call_next))

    assert response.status_code == 200
    assert len(response.headers["X-Request-ID"]) == 32


def test_visit_logging_middleware_attaches_stream_publish_after_redirect():
    middleware = VisitLoggingMiddleware(lambda scope, receive, send: None)
    request = SimpleNamespace(
        state=SimpleNamespace(
            short_url=SimpleNamespace(id=42, short_code="abc123")
        ),
        client=SimpleNamespace(host="192.0.2.10"),
    )

    async def call_next(_request):
        return Response(status_code=307)

    response = asyncio.run(middleware.dispatch(request, call_next))

    assert response.status_code == 307
    assert response.background.func.__name__ == "publish_visit_event"
    assert response.background.args == (42, "192.0.2.10", "abc123")
