"""Persistent URL and visit models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Sequence, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import Base

SHORT_URL_ID_SEQUENCE = Sequence("short_urls_id_seq")


class ShortURL(Base):
    __tablename__ = "short_urls"

    id: Mapped[int] = mapped_column(Integer, SHORT_URL_ID_SEQUENCE, primary_key=True)
    original_url: Mapped[str] = mapped_column(
        Text, unique=True, nullable=False, index=True
    )
    # The service allocates the PostgreSQL sequence value before insertion.
    short_code: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    counter: Mapped[ShortURLCounter] = relationship(
        back_populates="short_url", uselist=False, cascade="all, delete-orphan"
    )
    visits: Mapped[list[Visit]] = relationship(back_populates="short_url")


class ShortURLCounter(Base):
    __tablename__ = "short_url_counters"

    short_url_id: Mapped[int] = mapped_column(
        ForeignKey("short_urls.id", ondelete="CASCADE"), primary_key=True
    )
    visit_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    short_url: Mapped[ShortURL] = relationship(back_populates="counter")


class Visit(Base):
    __tablename__ = "visits"

    id: Mapped[int] = mapped_column(primary_key=True)
    short_url_id: Mapped[int] = mapped_column(
        ForeignKey("short_urls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    visited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    short_url: Mapped[ShortURL] = relationship(back_populates="visits")
