import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.analytics_worker import ensure_consumer_group, process_visit_batch
from app.application.service import publish_visit_event
from app.settings import settings


def _async_session_factory(session):
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=None)
    factory = MagicMock(return_value=context)
    return factory


def test_publish_visit_event_adds_redirect_event_to_redis_stream():
    redis_mock = MagicMock()
    redis_mock.xadd = AsyncMock(return_value="1710000000000-0")
    with patch("app.application.service.async_redis_client", redis_mock):
        event_id = asyncio.run(publish_visit_event(42, "192.0.2.10", "abc123"))

    assert event_id == "1710000000000-0"
    redis_mock.xadd.assert_awaited_once()
    stream, event = redis_mock.xadd.call_args.args[:2]
    assert stream == settings.analytics_stream
    assert event == {
        "short_url_id": "42",
        "ip_address": "192.0.2.10",
        "short_code": "abc123",
    }


def test_publish_visit_event_normalizes_missing_ip():
    redis_mock = MagicMock()
    redis_mock.xadd = AsyncMock()
    with patch("app.application.service.async_redis_client", redis_mock):
        asyncio.run(publish_visit_event(42, None, "abc123"))

    assert redis_mock.xadd.call_args.args[1]["ip_address"] == ""


def test_process_visit_batch_persists_invalidates_then_acknowledges_events():
    redis_mock = MagicMock()
    redis_mock.xack = AsyncMock()
    session = MagicMock()
    session_factory = _async_session_factory(session)

    with (
        patch("app.analytics_worker.record_visits_batch", new=AsyncMock()) as record,
        patch(
            "app.analytics_worker.invalidate_stats_cache", new=AsyncMock()
        ) as invalidate,
    ):
        asyncio.run(
            process_visit_batch(
                redis_mock,
                [
                    (
                        "1710000000000-0",
                        {
                            "short_url_id": "42",
                            "ip_address": "192.0.2.10",
                            "short_code": "abc123",
                        },
                    ),
                    (
                        "1710000000001-0",
                        {
                            "short_url_id": "42",
                            "ip_address": "192.0.2.11",
                            "short_code": "abc123",
                        },
                    ),
                ],
                session_factory,
            )
        )

    record.assert_awaited_once_with(session, [(42, "192.0.2.10"), (42, "192.0.2.11")])
    invalidate.assert_awaited_once_with(["abc123", "abc123"])
    redis_mock.xack.assert_awaited_once_with(
        settings.analytics_stream,
        settings.analytics_consumer_group,
        "1710000000000-0",
        "1710000000001-0",
    )


def test_process_visit_batch_does_not_acknowledge_when_database_write_fails():
    redis_mock = MagicMock()
    redis_mock.xack = AsyncMock()
    session = MagicMock()
    session_factory = _async_session_factory(session)

    with (
        patch(
            "app.analytics_worker.record_visits_batch",
            new=AsyncMock(side_effect=RuntimeError("database unavailable")),
        ),
        patch(
            "app.analytics_worker.invalidate_stats_cache", new=AsyncMock()
        ) as invalidate,
        pytest.raises(RuntimeError, match="database unavailable"),
    ):
        asyncio.run(
            process_visit_batch(
                redis_mock,
                [("1710000000000-0", {"short_url_id": "42", "ip_address": ""})],
                session_factory,
            )
        )

    redis_mock.xack.assert_not_called()
    invalidate.assert_not_awaited()


def test_ensure_consumer_group_tolerates_an_existing_group():
    from redis.exceptions import ResponseError

    redis_mock = MagicMock()
    redis_mock.xgroup_create = AsyncMock(
        side_effect=ResponseError("BUSYGROUP Consumer Group name already exists")
    )

    asyncio.run(ensure_consumer_group(redis_mock))

    redis_mock.xgroup_create.assert_awaited_once_with(
        name=settings.analytics_stream,
        groupname=settings.analytics_consumer_group,
        id="0",
        mkstream=True,
    )
