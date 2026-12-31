"""HTTP API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.service import (
    URLCreationError,
    URLStorageError,
    create_or_get_url,
)
from app.application.view import get_short_url, get_short_url_stats
from app.infrastructure.database import get_async_session
from app.interface.schemas import ShortenRequest, ShortenResponse, StatsResponse
from app.settings import settings

router = APIRouter()


@router.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    """Report that this API process is ready to receive traffic."""
    return {"status": "ok"}


@router.post(
    "/shorten", response_model=ShortenResponse, status_code=status.HTTP_201_CREATED
)
async def shorten(
    payload: ShortenRequest,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    try:
        short_url = await create_or_get_url(session, str(payload.long_url))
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
async def stats(
    short_code: str,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    result = await get_short_url_stats(session, short_code)
    if result is None:
        raise HTTPException(status_code=404, detail="short code not found")
    resolved_short_code, visit_count = result
    return StatsResponse(short_code=resolved_short_code, visit_count=visit_count)


@router.get(
    "/{short_code}",
    response_class=RedirectResponse,
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
)
async def redirect(
    short_code: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    short_url = await get_short_url(session, short_code)
    if short_url is None:
        raise HTTPException(status_code=404, detail="short code not found")
    request.state.short_url = short_url
    return RedirectResponse(
        short_url.original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT
    )
