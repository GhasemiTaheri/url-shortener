"""Read-only application operations for short URLs."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.cache import (
    get_redirect_cache,
    get_stats_cache,
    set_redirect_cache,
    set_stats_cache,
)
from app.infrastructure.models import ShortURL, ShortURLCounter


async def get_short_url(session: AsyncSession, short_code: str) -> ShortURL | None:
    """Return the URL identified by ``short_code`` asynchronously."""

    cached = await get_redirect_cache(short_code)
    if cached is not None:
        return ShortURL(
            id=cached.short_url_id,
            short_code=short_code,
            original_url=cached.original_url,
        )

    short_url = await session.scalar(
        select(ShortURL).where(ShortURL.short_code == short_code)
    )
    if short_url is not None:
        await set_redirect_cache(short_code, short_url.id, short_url.original_url)
    return short_url


async def get_short_url_by_original_url(
    session: AsyncSession, original_url: str
) -> ShortURL | None:
    """Return the URL matching ``original_url`` asynchronously."""

    return await session.scalar(
        select(ShortURL).where(ShortURL.original_url == original_url)
    )


async def get_short_url_stats(
    session: AsyncSession, short_code: str
) -> tuple[str, int] | None:
    """Return aggregate statistics asynchronously."""

    cached_count = await get_stats_cache(short_code)
    if cached_count is not None:
        return short_code, cached_count

    result = (
        await session.execute(
            select(ShortURL.short_code, ShortURLCounter.visit_count)
            .join(ShortURLCounter, ShortURLCounter.short_url_id == ShortURL.id)
            .where(ShortURL.short_code == short_code)
        )
    ).one_or_none()

    if result is None:
        return None

    await set_stats_cache(result.short_code, result.visit_count)
    return result.short_code, result.visit_count
