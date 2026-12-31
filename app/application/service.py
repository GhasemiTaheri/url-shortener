"""URL lifecycle and analytics persistence operations."""

import string

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.infrastructure.models import ShortURL, Visit
from app.application.view import get_short_url_by_original_url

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


def create_or_get_url(session: Session, original_url: str) -> ShortURL:
    """Create a URL, resolving concurrent duplicates through the DB constraint."""

    candidate = ShortURL(original_url=original_url)
    session.add(candidate)
    try:
        # Flush obtains the database-generated primary key while keeping the
        # insert and code assignment in one transaction.
        session.flush()
        candidate.short_code = make_code(candidate.id)
        session.commit()
        session.refresh(candidate)
        return candidate

    except IntegrityError:
        session.rollback()

        try:
            existing = get_short_url_by_original_url(session, original_url)

        except SQLAlchemyError as error:
            raise URLStorageError(
                "could not resolve the URL creation conflict"
            ) from error

        if existing:
            return existing

        raise URLCreationError("could not create the short URL")

    except SQLAlchemyError as error:
        session.rollback()
        raise URLStorageError("could not persist the short URL") from error


def record_visit(session_factory, short_url_id: int, ip_address: str | None) -> None:
    """Insert a visit and increment its aggregate atomically."""

    with session_factory() as session:
        try:
            session.add(Visit(short_url_id=short_url_id, ip_address=ip_address))
            result = session.execute(
                update(ShortURL)
                .where(ShortURL.id == short_url_id)
                .values(visit_count=ShortURL.visit_count + 1)
            )
            if result.rowcount != 1:
                session.rollback()
                return
            session.commit()
        except Exception:
            session.rollback()
            raise
