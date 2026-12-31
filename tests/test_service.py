import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.sql.dml import Insert, Update

from app.application.service import (
    URLCreationError,
    URLStorageError,
    create_or_get_url,
    make_code,
    record_visits_batch,
)
from app.infrastructure.models import ShortURL, ShortURLCounter


def test_make_code_encodes_database_id_as_base62():
    assert make_code(0) == "0"
    assert make_code(61) == "Z"
    assert make_code(62) == "10"
    assert make_code(3843) == "ZZ"
    assert make_code(3844) == "100"


def test_create_or_get_url_assigns_code_and_commits():
    session = MagicMock()
    session.scalar = AsyncMock(return_value=62)
    session.commit = AsyncMock()

    result = asyncio.run(create_or_get_url(session, "https://example.com/article"))

    assert isinstance(result, ShortURL)
    assert isinstance(result.counter, ShortURLCounter)
    assert result.original_url == "https://example.com/article"
    assert result.short_code == "10"
    session.scalar.assert_awaited_once()
    session.commit.assert_awaited_once_with()
    session.refresh.assert_not_called()


def test_create_or_get_url_returns_existing_url_after_concurrent_conflict():
    session = MagicMock()
    session.scalar = AsyncMock(return_value=7)
    session.commit = AsyncMock(
        side_effect=IntegrityError("insert", {}, Exception("duplicate"))
    )
    session.rollback = AsyncMock()
    existing = ShortURL(
        id=7,
        original_url="https://example.com/article",
        short_code="7",
    )

    with patch(
        "app.application.service.get_short_url_by_original_url",
        new=AsyncMock(return_value=existing),
    ) as lookup:
        result = asyncio.run(create_or_get_url(session, existing.original_url))

    assert result is existing
    session.rollback.assert_awaited_once_with()
    lookup.assert_awaited_once_with(session, existing.original_url)


def test_create_or_get_url_raises_creation_error_when_conflict_has_no_existing_row():
    session = MagicMock()
    session.scalar = AsyncMock(return_value=7)
    session.commit = AsyncMock(
        side_effect=IntegrityError("insert", {}, Exception("duplicate"))
    )
    session.rollback = AsyncMock()

    with (
        patch(
            "app.application.service.get_short_url_by_original_url",
            new=AsyncMock(return_value=None),
        ),
        pytest.raises(URLCreationError),
    ):
        asyncio.run(create_or_get_url(session, "https://example.com/missing"))

    session.rollback.assert_awaited_once_with()


def test_create_or_get_url_wraps_database_failure():
    session = MagicMock()
    session.scalar = AsyncMock(return_value=7)
    session.commit = AsyncMock(side_effect=SQLAlchemyError("database unavailable"))
    session.rollback = AsyncMock()

    with pytest.raises(URLStorageError):
        asyncio.run(create_or_get_url(session, "https://example.com/article"))

    session.rollback.assert_awaited_once_with()


def test_create_or_get_url_wraps_sequence_allocation_failure():
    session = MagicMock()
    session.scalar = AsyncMock(side_effect=SQLAlchemyError("database unavailable"))
    session.rollback = AsyncMock()

    with pytest.raises(URLStorageError):
        asyncio.run(create_or_get_url(session, "https://example.com/article"))

    session.rollback.assert_awaited_once_with()
    session.add.assert_not_called()


def test_create_or_get_url_wraps_lookup_failure_after_conflict():
    session = MagicMock()
    session.scalar = AsyncMock(return_value=7)
    session.commit = AsyncMock(
        side_effect=IntegrityError("insert", {}, Exception("duplicate"))
    )
    session.rollback = AsyncMock()

    with (
        patch(
            "app.application.service.get_short_url_by_original_url",
            new=AsyncMock(side_effect=SQLAlchemyError("database unavailable")),
        ),
        pytest.raises(URLStorageError),
    ):
        asyncio.run(create_or_get_url(session, "https://example.com/article"))

    session.rollback.assert_awaited_once_with()


def test_record_visits_batch_bulk_inserts_and_updates_counters_once():
    session = MagicMock()
    session.execute = AsyncMock(side_effect=[MagicMock(), MagicMock()])
    session.commit = AsyncMock()

    asyncio.run(
        record_visits_batch(
            session,
            [(42, "192.0.2.10"), (42, "192.0.2.11"), (7, None)],
        )
    )

    assert session.execute.await_count == 2
    visit_insert, counter_update = (
        call.args[0] for call in session.execute.await_args_list
    )
    assert isinstance(visit_insert, Insert)
    assert isinstance(counter_update, Update)
    assert session.execute.await_args_list[0].args[1] == [
        {"short_url_id": 42, "ip_address": "192.0.2.10"},
        {"short_url_id": 42, "ip_address": "192.0.2.11"},
        {"short_url_id": 7, "ip_address": None},
    ]
    session.commit.assert_awaited_once_with()


def test_record_visits_batch_rolls_back_when_bulk_write_fails():
    session = MagicMock()
    session.execute = AsyncMock(side_effect=RuntimeError("database unavailable"))
    session.rollback = AsyncMock()
    session.commit = AsyncMock()

    with pytest.raises(RuntimeError, match="database unavailable"):
        asyncio.run(record_visits_batch(session, [(42, None)]))

    session.rollback.assert_awaited_once_with()
    session.commit.assert_not_awaited()
