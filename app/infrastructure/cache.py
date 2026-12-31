"""Best-effort Redis caches for stable redirects and short-lived statistics."""

import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass

from redis.exceptions import RedisError

from app.infrastructure.metrics import CACHE_OPERATIONS
from app.infrastructure.redis import async_redis_client
from app.settings import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CachedRedirect:
    """The fields required to serve a redirect and publish analytics."""

    short_url_id: int
    original_url: str


def _redirect_key(short_code: str) -> str:
    return f"{settings.redirect_cache_prefix}{short_code}"


def _stats_key(short_code: str) -> str:
    return f"{settings.stats_cache_prefix}{short_code}"


async def get_redirect_cache(short_code: str) -> CachedRedirect | None:
    """Return a cached redirect, or miss if Redis is unavailable or invalid."""

    try:
        value = await async_redis_client.get(_redirect_key(short_code))
        if value is None:
            CACHE_OPERATIONS.labels("redirect", "get", "miss").inc()
            return None
        CACHE_OPERATIONS.labels("redirect", "get", "hit").inc()
        payload = json.loads(value)
        cached_redirect = CachedRedirect(
            short_url_id=int(payload["short_url_id"]),
            original_url=str(payload["original_url"]),
        )
        try:
            await async_redis_client.expire(
                _redirect_key(short_code), settings.redirect_cache_ttl
            )
        except RedisError:
            logger.warning("redirect cache TTL refresh failed", exc_info=True)
        return cached_redirect
    except RedisError, KeyError, TypeError, ValueError, json.JSONDecodeError:
        CACHE_OPERATIONS.labels("redirect", "get", "error").inc()
        logger.warning("redirect cache read failed", exc_info=True)
        return None


async def set_redirect_cache(
    short_code: str, short_url_id: int, original_url: str
) -> None:
    """Cache an immutable redirect without an expiry."""

    try:
        await async_redis_client.set(
            _redirect_key(short_code),
            json.dumps({"short_url_id": short_url_id, "original_url": original_url}),
            ex=settings.redirect_cache_ttl,
        )
        CACHE_OPERATIONS.labels("redirect", "set", "success").inc()
    except RedisError:
        CACHE_OPERATIONS.labels("redirect", "set", "error").inc()
        logger.warning("redirect cache write failed", exc_info=True)


async def get_stats_cache(short_code: str) -> int | None:
    """Return a cached count, preserving zero as a valid cached value."""

    try:
        value = await async_redis_client.get(_stats_key(short_code))
        if value is None:
            CACHE_OPERATIONS.labels("stats", "get", "miss").inc()
            return None
        CACHE_OPERATIONS.labels("stats", "get", "hit").inc()
        return int(value)
    except RedisError, ValueError, TypeError:
        CACHE_OPERATIONS.labels("stats", "get", "error").inc()
        logger.warning("stats cache read failed", exc_info=True)
        return None


async def set_stats_cache(short_code: str, visit_count: int) -> None:
    """Cache statistics for a short period because analytics are eventual."""

    try:
        await async_redis_client.set(
            _stats_key(short_code),
            str(visit_count),
            ex=settings.stats_cache_ttl,
        )
        CACHE_OPERATIONS.labels("stats", "set", "success").inc()
    except RedisError:
        CACHE_OPERATIONS.labels("stats", "set", "error").inc()
        logger.warning("stats cache write failed", exc_info=True)


async def invalidate_stats_cache(short_codes: Iterable[str]) -> None:
    """Remove changed statistics after a successful analytics transaction."""

    keys = [_stats_key(short_code) for short_code in set(short_codes)]
    if not keys:
        return
    try:
        await async_redis_client.delete(*keys)
    except RedisError:
        logger.warning("stats cache invalidation failed", exc_info=True)
