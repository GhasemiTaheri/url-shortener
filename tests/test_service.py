from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.sql.dml import Update

from app.application.service import (
    URLCreationError,
    URLStorageError,
    create_or_get_url,
    make_code,
    record_visit,
)
from app.infrastructure.models import ShortURL, Visit


def test_make_code_encodes_database_id_as_base62():
    assert make_code(0) == "0"
    assert make_code(61) == "Z"
    assert make_code(62) == "10"
    assert make_code(3843) == "ZZ"
    assert make_code(3844) == "100"


def test_create_or_get_url_assigns_code_and_commits():
    session = MagicMock()

    def assign_database_id():
        session.add.call_args.args[0].id = 62

    session.flush.side_effect = assign_database_id

    result = create_or_get_url(session, "https://example.com/article")

    assert isinstance(result, ShortURL)
    assert result.original_url == "https://example.com/article"
    assert result.short_code == "10"
    session.flush.assert_called_once_with()
    session.commit.assert_called_once_with()
    session.refresh.assert_called_once_with(result)


def test_create_or_get_url_returns_existing_url_after_concurrent_conflict():
    session = MagicMock()
    existing = ShortURL(
        id=7,
        original_url="https://example.com/article",
        short_code="7",
    )
    session.flush.side_effect = IntegrityError("insert", {}, Exception("duplicate"))

    with patch(
        "app.application.service.get_short_url_by_original_url",
        return_value=existing,
    ) as lookup:
        result = create_or_get_url(session, existing.original_url)

    assert result is existing
    session.rollback.assert_called_once_with()
    session.commit.assert_not_called()
    lookup.assert_called_once_with(session, existing.original_url)


def test_create_or_get_url_raises_creation_error_when_conflict_has_no_existing_row():
    session = MagicMock()
    session.flush.side_effect = IntegrityError("insert", {}, Exception("duplicate"))

    with (
        patch(
            "app.application.service.get_short_url_by_original_url",
            return_value=None,
        ),
        pytest.raises(URLCreationError),
    ):
        create_or_get_url(session, "https://example.com/missing")

    session.rollback.assert_called_once_with()


def test_create_or_get_url_wraps_database_failure():
    session = MagicMock()
    session.flush.side_effect = SQLAlchemyError("database unavailable")

    with pytest.raises(URLStorageError):
        create_or_get_url(session, "https://example.com/article")

    session.rollback.assert_called_once_with()
    session.commit.assert_not_called()


def test_create_or_get_url_wraps_lookup_failure_after_conflict():
    session = MagicMock()
    session.flush.side_effect = IntegrityError("insert", {}, Exception("duplicate"))

    with (
        patch(
            "app.application.service.get_short_url_by_original_url",
            side_effect=SQLAlchemyError("database unavailable"),
        ),
        pytest.raises(URLStorageError),
    ):
        create_or_get_url(session, "https://example.com/article")

    session.rollback.assert_called_once_with()


def test_record_visit_inserts_visit_and_atomically_increments_counter():
    session = MagicMock()
    session.execute.return_value.rowcount = 1
    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    record_visit(session_factory, short_url_id=42, ip_address="192.0.2.10")

    visit = session.add.call_args.args[0]
    assert isinstance(visit, Visit)
    assert visit.short_url_id == 42
    assert visit.ip_address == "192.0.2.10"
    statement = session.execute.call_args.args[0]
    assert isinstance(statement, Update)
    session.commit.assert_called_once_with()
    session.rollback.assert_not_called()


def test_record_visit_rolls_back_when_short_url_was_not_updated():
    session = MagicMock()
    session.execute.return_value.rowcount = 0
    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    record_visit(session_factory, short_url_id=404, ip_address=None)

    session.rollback.assert_called_once_with()
    session.commit.assert_not_called()


def test_record_visit_rolls_back_and_reraises_database_failure():
    session = MagicMock()
    session.execute.side_effect = RuntimeError("database unavailable")
    session_factory = MagicMock()
    session_factory.return_value.__enter__.return_value = session

    with pytest.raises(RuntimeError, match="database unavailable"):
        record_visit(session_factory, short_url_id=42, ip_address=None)

    session.rollback.assert_called_once_with()
    session.commit.assert_not_called()
