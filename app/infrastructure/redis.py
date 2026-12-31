"""Redis client configuration for asynchronous application work."""

from redis.asyncio import Redis as AsyncRedis

from app.settings import settings

async_redis_client: AsyncRedis = AsyncRedis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=settings.redis_connect_timeout,
    socket_timeout=settings.redis_socket_timeout,
    health_check_interval=30,
    retry_on_timeout=True,
)
