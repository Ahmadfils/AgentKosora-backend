"""Shared API response schemas."""

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    detail: str
    request_id: str | None = None


class MessageResponse(BaseModel):
    message: str
