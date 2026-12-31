"""Asynchronous database engine and session configuration."""

from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.infrastructure.metrics import DB_POOL_CHECKOUTS, DB_POOL_CONNECTIONS
from app.settings import settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def _async_database_url(database_url: str) -> str:
    """Use asyncpg for every database session."""

    if database_url.startswith("postgresql+asyncpg://"):
        return database_url

    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return database_url


async_engine = create_async_engine(
    _async_database_url(settings.database_url),
    pool_pre_ping=True,
    pool_size=settings.pool_size,
    max_overflow=settings.max_overflow,
    pool_timeout=settings.pool_timeout,
)


@event.listens_for(async_engine.sync_engine, "checkout")
def record_async_pool_checkout(dbapi_connection, connection_record, connection_proxy):
    """Record an asynchronous API connection checkout."""

    del dbapi_connection, connection_record, connection_proxy
    DB_POOL_CHECKOUTS.inc()
    DB_POOL_CONNECTIONS.labels("checked_out").set(async_engine.pool.checkedout())
    DB_POOL_CONNECTIONS.labels("overflow").set(async_engine.pool.overflow())


@event.listens_for(async_engine.sync_engine, "checkin")
def record_async_pool_checkin(dbapi_connection, connection_record):
    """Record an asynchronous API connection return."""

    del dbapi_connection, connection_record
    DB_POOL_CONNECTIONS.labels("checked_out").set(async_engine.pool.checkedout())
    DB_POOL_CONNECTIONS.labels("overflow").set(async_engine.pool.overflow())


AsyncSessionFactory = async_sessionmaker(
    bind=async_engine, class_=AsyncSession, autoflush=False, expire_on_commit=False
)


async def get_async_session() -> AsyncGenerator[AsyncSession]:
    """Yield one non-blocking database session per API request."""

    async with AsyncSessionFactory() as session:
        yield session
