"""Student roster schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StudentCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    class_name: str | None = Field(default=None, max_length=120)


class StudentUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    email: EmailStr | None = None
    class_name: str | None = Field(default=None, max_length=120)
    is_favorite: bool | None = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    class_name: str | None = None
    is_favorite: bool
    created_at: datetime


class StudentImportRequest(BaseModel):
    students: list[StudentCreate] = Field(min_length=1, max_length=500)


class StudentImportResponse(BaseModel):
    created: int
    updated: int
    skipped: int
    students: list[StudentOut]


class StudentListResponse(BaseModel):
    items: list[StudentOut]
    total: int
