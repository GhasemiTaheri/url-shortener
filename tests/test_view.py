import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.application.view import get_short_url, get_short_url_stats
from app.infrastructure.cache import CachedRedirect
from app.infrastructure.models import ShortURL


def test_get_short_url_stats_reads_the_dedicated_counter_result():
    session = MagicMock()
    session.execute = AsyncMock()
    session.execute.return_value = SimpleNamespace(
        one_or_none=MagicMock(
            return_value=SimpleNamespace(short_code="abc", visit_count=12)
        )
    )

    with (
        patch("app.application.view.get_stats_cache", new=AsyncMock(return_value=None)),
        patch("app.application.view.set_stats_cache", new=AsyncMock()),
    ):
        result = asyncio.run(get_short_url_stats(session, "abc"))

    assert result == ("abc", 12)
    statement = session.execute.await_args.args[0]
    assert statement.whereclause is not None
    assert "short_url_counters" in str(statement)


def test_get_short_url_returns_cached_redirect_without_database_query():
    session = MagicMock()

    with patch(
        "app.application.view.get_redirect_cache",
        new=AsyncMock(return_value=CachedRedirect(42, "https://example.com")),
    ):
        result = asyncio.run(get_short_url(session, "abc"))

    assert result is not None
    assert result.id == 42
    assert result.short_code == "abc"
    assert result.original_url == "https://example.com"
    session.scalar.assert_not_called()


def test_get_short_url_populates_cache_after_database_miss():
    session = MagicMock()
    session.scalar = AsyncMock()
    short_url = ShortURL(id=42, short_code="abc", original_url="https://example.com")
    session.scalar.return_value = short_url

    with (
        patch(
            "app.application.view.get_redirect_cache", new=AsyncMock(return_value=None)
        ),
        patch("app.application.view.set_redirect_cache", new=AsyncMock()) as set_cache,
    ):
        result = asyncio.run(get_short_url(session, "abc"))

    assert result is short_url
    set_cache.assert_awaited_once_with("abc", 42, "https://example.com")


def test_get_short_url_stats_uses_cached_count_without_database_query():
    session = MagicMock()

    with patch("app.application.view.get_stats_cache", new=AsyncMock(return_value=12)):
        result = asyncio.run(get_short_url_stats(session, "abc"))

    assert result == ("abc", 12)
    session.execute.assert_not_called()
