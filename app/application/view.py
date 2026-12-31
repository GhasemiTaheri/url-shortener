"""Read-only application operations for short URLs."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.models import ShortURL


def get_short_url(session: Session, short_code: str) -> ShortURL | None:
    """Return the URL identified by ``short_code``, if it exists."""

    return session.scalar(select(ShortURL).where(ShortURL.short_code == short_code))


def get_short_url_by_original_url(
    session: Session, original_url: str
) -> ShortURL | None:
    """Return the URL matching ``original_url``, if it exists."""

    return session.scalar(select(ShortURL).where(ShortURL.original_url == original_url))
