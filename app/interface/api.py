"""HTTP API routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.application.service import URLCreationError, URLStorageError, create_or_get_url
from app.application.view import get_short_url
from app.infrastructure.database import get_session
from app.interface.schemas import ShortenRequest, ShortenResponse, StatsResponse
from app.settings import settings

router = APIRouter()


@router.post(
    "/shorten", response_model=ShortenResponse, status_code=status.HTTP_201_CREATED
)
def shorten(payload: ShortenRequest, session: Session = Depends(get_session)):
    try:
        short_url = create_or_get_url(session, str(payload.long_url))
    except URLCreationError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="could not create the short URL",
        ) from error
    except URLStorageError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="URL storage is temporarily unavailable",
        ) from error

    base_url = str(settings.public_base_url).rstrip("/")
    return ShortenResponse(
        short_code=short_url.short_code, short_url=f"{base_url}/{short_url.short_code}"
    )


@router.get("/stats/{short_code}", response_model=StatsResponse)
def stats(short_code: str, session: Session = Depends(get_session)):
    short_url = get_short_url(session, short_code)
    if short_url is None:
        raise HTTPException(status_code=404, detail="short code not found")
    return StatsResponse(
        short_code=short_url.short_code, visit_count=short_url.visit_count
    )


@router.get(
    "/{short_code}",
    response_class=RedirectResponse,
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
)
def redirect(
    short_code: str, request: Request, session: Session = Depends(get_session)
):
    short_url = get_short_url(session, short_code)
    if short_url is None:
        raise HTTPException(status_code=404, detail="short code not found")
    request.state.short_url = short_url
    return RedirectResponse(
        short_url.original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT
    )
