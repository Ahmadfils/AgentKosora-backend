"""Declarative base and shared model helpers."""

from datetime import UTC, datetime

from sqlalchemy.orm import DeclarativeBase


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite stores naive datetimes; keep one convention)."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


def import_models() -> None:
    """Import every model module so Base.metadata is complete."""
    from app.models import batch, correction, exam, user  # noqa: F401
