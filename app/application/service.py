"""URL lifecycle and analytics persistence operations."""

import string
from collections import Counter

from sqlalchemy import case, func, insert, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.view import get_short_url_by_original_url
from app.infrastructure.models import (
    SHORT_URL_ID_SEQUENCE,
    ShortURL,
    ShortURLCounter,
    Visit,
)
from app.infrastructure.redis import async_redis_client
from app.settings import settings

BASE62_ALPHABET = string.digits + string.ascii_letters


class URLCreationError(Exception):
    """The URL could not be created or resolved after a database conflict."""


class URLStorageError(Exception):
    """The URL store could not complete the requested operation."""


def make_code(value: int) -> str:
    """Encode a database-generated ID as a collision-free Base62 code."""

    code = ""
    while value:
        value, remainder = divmod(value, len(BASE62_ALPHABET))
        code = BASE62_ALPHABET[remainder] + code
    return code or BASE62_ALPHABET[0]


async def create_or_get_url(session: AsyncSession, original_url: str) -> ShortURL:
    """Create a URL asynchronously, resolving concurrent duplicates."""

    try:
        allocated_id = await session.scalar(select(SHORT_URL_ID_SEQUENCE.next_value()))
        if allocated_id is None:
            raise URLStorageError("could not allocate a short URL id")

        candidate = ShortURL(
            id=allocated_id,
            original_url=original_url,
            short_code=make_code(allocated_id),
            counter=ShortURLCounter(visit_count=0),
        )
        session.add(candidate)
        await session.commit()
        return candidate
    except IntegrityError:
        await session.rollback()
        try:
            existing = await get_short_url_by_original_url(session, original_url)
        except SQLAlchemyError as error:
            raise URLStorageError(
                "could not resolve the URL creation conflict"
            ) from error
        if existing:
            return existing
        raise URLCreationError("could not create the short URL")
    except URLStorageError:
        await session.rollback()
        raise
    except SQLAlchemyError as error:
        await session.rollback()
        raise URLStorageError("could not persist the short URL") from error


async def record_visits_batch(
    session: AsyncSession,
    events: list[tuple[int, str | None]],
) -> None:
    """Persist visits and aggregate counters in one database transaction.

    The visit insert uses SQLAlchemy's executemany path. Counter increments are
    grouped by short URL and applied by one ``UPDATE ... CASE`` statement.
    """

    event_list = list(events)
    if not event_list:
        return

    visit_rows = [
        {"short_url_id": short_url_id, "ip_address": ip_address}
        for short_url_id, ip_address in event_list
    ]
    visit_counts = Counter(short_url_id for short_url_id, _ in event_list)

    try:
        await session.execute(insert(Visit), visit_rows)
        await session.execute(
            update(ShortURLCounter)
            .where(ShortURLCounter.short_url_id.in_(visit_counts))
            .values(
                visit_count=ShortURLCounter.visit_count
                + case(
                    visit_counts,
                    value=ShortURLCounter.short_url_id,
                    else_=0,
                ),
                updated_at=func.now(),
            )
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise


async def publish_visit_event(
    short_url_id: int, ip_address: str | None, short_code: str
) -> bytes | str:
    """Publish a redirect visit asynchronously to the Redis analytics stream."""

    return await async_redis_client.xadd(
        settings.analytics_stream,
        {
            "short_url_id": str(short_url_id),
            "ip_address": ip_address or "",
            "short_code": short_code,
        },
        maxlen=settings.analytics_stream_maxlen,
        approximate=True,
    )
