"""Redis Streams worker that persists redirect analytics in PostgreSQL."""

import asyncio
import logging
import socket
import time
from collections.abc import Callable

from prometheus_client import start_http_server
from redis.asyncio import Redis
from redis.exceptions import RedisError, ResponseError

from app.application.service import record_visits_batch
from app.infrastructure.database import AsyncSessionFactory
from app.infrastructure.metrics import (
    ANALYTICS_BATCH_DURATION,
    ANALYTICS_BATCHES,
    ANALYTICS_EVENTS,
)
from app.infrastructure.observability import configure_logging
from app.infrastructure.redis import async_redis_client
from app.infrastructure.sentry import init_sentry
from app.settings import settings

logger = logging.getLogger(__name__)


async def ensure_consumer_group(client: Redis) -> None:
    """Create the analytics consumer group if it does not already exist."""

    try:
        await client.xgroup_create(
            name=settings.analytics_stream,
            groupname=settings.analytics_consumer_group,
            id="0",
            mkstream=True,
        )
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise


async def process_visit_batch(
    client: Redis,
    entries: list[tuple[str, dict[str, str]]],
    session_factory: Callable = AsyncSessionFactory,
) -> None:
    """Persist a batch and acknowledge events only after the DB commits."""

    started = time.perf_counter()
    events = [
        (int(event["short_url_id"]), event.get("ip_address") or None)
        for _, event in entries
    ]

    try:
        async with session_factory() as session:
            await record_visits_batch(session, events)

        await client.xack(
            settings.analytics_stream,
            settings.analytics_consumer_group,
            *(event_id for event_id, _ in entries),
        )
    except Exception:
        ANALYTICS_BATCHES.labels("failure").inc()
        raise
    else:
        ANALYTICS_BATCHES.labels("success").inc()
        ANALYTICS_EVENTS.inc(len(events))
    finally:
        ANALYTICS_BATCH_DURATION.observe(time.perf_counter() - started)


async def reclaim_pending_events(
    client: Redis, consumer: str
) -> list[tuple[str, dict[str, str]]]:
    """Claim events left pending by a crashed or unavailable worker."""

    _, entries, _ = await client.xautoclaim(
        name=settings.analytics_stream,
        groupname=settings.analytics_consumer_group,
        consumername=consumer,
        min_idle_time=5_000,
        start_id="0-0",
        count=settings.analytics_batch_size,
    )
    return entries


async def run_worker(
    client: Redis = async_redis_client,
    session_factory: Callable = AsyncSessionFactory,
    consumer_name: str | None = None,
) -> None:
    """Consume visit events forever, leaving failed events pending for retry."""

    configure_logging()
    init_sentry()
    start_http_server(settings.analytics_metrics_port, addr="0.0.0.0")
    consumer = (
        consumer_name or f"{settings.analytics_consumer_name}-{socket.gethostname()}"
    )
    while True:
        try:
            await ensure_consumer_group(client)
            break
        except RedisError as error:
            logger.warning(
                "Redis unavailable while creating consumer group (%s); retrying in %.1fs",
                error,
                settings.redis_retry_delay,
            )
            await asyncio.sleep(settings.redis_retry_delay)

    logger.info(
        "analytics worker started stream=%s group=%s consumer=%s",
        settings.analytics_stream,
        settings.analytics_consumer_group,
        consumer,
    )

    while True:
        try:
            pending_events = await reclaim_pending_events(client, consumer)
        except RedisError as error:
            logger.warning(
                "Redis unavailable while reclaiming analytics events (%s); retrying in %.1fs",
                error,
                settings.redis_retry_delay,
            )
            await asyncio.sleep(settings.redis_retry_delay)
            continue

        if pending_events:
            try:
                await process_visit_batch(client, pending_events, session_factory)
            except RedisError as error:
                logger.warning(
                    "Redis acknowledgement failed for pending batch: %s", error
                )
            except Exception:
                logger.exception("failed to retry analytics batch")

        try:
            messages = await client.xreadgroup(
                groupname=settings.analytics_consumer_group,
                consumername=consumer,
                streams={settings.analytics_stream: ">"},
                count=settings.analytics_batch_size,
                block=5_000,
            )
        except RedisError as error:
            logger.warning(
                "Redis unavailable while reading analytics events (%s); retrying in %.1fs",
                error,
                settings.redis_retry_delay,
            )
            await asyncio.sleep(settings.redis_retry_delay)
            continue

        for _, entries in messages:
            if not entries:
                continue
            try:
                await process_visit_batch(client, entries, session_factory)
            except RedisError as error:
                logger.warning(
                    "Redis acknowledgement failed for analytics batch: %s", error
                )
            except Exception:
                logger.exception("failed to process analytics batch")


if __name__ == "__main__":
    asyncio.run(run_worker())
