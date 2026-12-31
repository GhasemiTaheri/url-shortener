"""Optional Sentry error monitoring configuration."""

import logging

import sentry_sdk

from app.settings import settings

logger = logging.getLogger(__name__)


def init_sentry() -> bool:
    """Initialize Sentry when a DSN is configured.

    Returning a boolean makes startup behavior easy to verify without exposing
    the DSN or requiring a Sentry account in local development.
    """

    if not settings.sentry_dsn:
        logger.info("Sentry is disabled because SENTRY_DSN is not configured")
        return False

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        traces_sample_rate=settings.sentry_traces_sample_rate,
    )
    logger.info(
        "Sentry initialized environment=%s traces_sample_rate=%.3f",
        settings.sentry_environment,
        settings.sentry_traces_sample_rate,
    )
    return True
