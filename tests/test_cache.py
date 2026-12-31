import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.infrastructure.cache import (
    CachedRedirect,
    get_redirect_cache,
    get_stats_cache,
    set_redirect_cache,
    set_stats_cache,
)
from app.settings import settings


def test_redirect_cache_sets_a_thirty_minute_ttl():
    redis_mock = MagicMock()

    redis_mock.set = AsyncMock()
    with patch("app.infrastructure.cache.async_redis_client", redis_mock):
        asyncio.run(set_redirect_cache("abc", 42, "https://example.com"))

    redis_mock.set.assert_awaited_once()
    assert redis_mock.set.call_args.kwargs["ex"] == settings.redirect_cache_ttl
    assert settings.redirect_cache_ttl == 1_800


def test_redirect_cache_hit_refreshes_the_sliding_ttl():
    redis_mock = MagicMock()
    redis_mock.get.return_value = (
        '{"short_url_id": 42, "original_url": "https://example.com"}'
    )

    redis_mock.get = AsyncMock(return_value=redis_mock.get.return_value)
    redis_mock.expire = AsyncMock()
    with patch("app.infrastructure.cache.async_redis_client", redis_mock):
        result = asyncio.run(get_redirect_cache("abc"))

    assert result == CachedRedirect(42, "https://example.com")
    redis_mock.expire.assert_awaited_once_with(
        "url-shortener:redirect:abc", settings.redirect_cache_ttl
    )


def test_stats_cache_preserves_zero_as_a_cache_hit():
    redis_mock = MagicMock()
    redis_mock.get = AsyncMock(return_value="0")

    with patch("app.infrastructure.cache.async_redis_client", redis_mock):
        result = asyncio.run(get_stats_cache("abc"))

    assert result == 0
    redis_mock.get.assert_awaited_once_with("url-shortener:stats:abc")


def test_stats_cache_uses_the_configured_short_ttl():
    redis_mock = MagicMock()
    redis_mock.set = AsyncMock()

    with patch("app.infrastructure.cache.async_redis_client", redis_mock):
        asyncio.run(set_stats_cache("abc", 12))

    redis_mock.set.assert_awaited_once_with(
        "url-shortener:stats:abc", "12", ex=settings.stats_cache_ttl
    )


def test_redirect_cache_returns_a_miss_when_redis_is_unavailable():
    from redis.exceptions import RedisError

    redis_mock = MagicMock()
    redis_mock.get = AsyncMock(side_effect=RedisError("redis unavailable"))

    with patch("app.infrastructure.cache.async_redis_client", redis_mock):
        result = asyncio.run(get_redirect_cache("abc"))

    assert result is None
