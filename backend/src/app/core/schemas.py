import uuid as uuid_pkg
from datetime import UTC, datetime
from enum import Enum
from typing import Any

import lexorank
from pydantic import BaseModel, Field, field_serializer, model_validator


class HealthCheck(BaseModel):
    name: str
    version: str
    description: str


# -------------- mixins --------------
class UUIDSchema(BaseModel):
    uuid: uuid_pkg.UUID = Field(default_factory=uuid_pkg.uuid4)


class TimestampSchema(BaseModel):
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: datetime | None = Field(default=None)

    @field_serializer("created_at")
    def serialize_dt(self, created_at: datetime | None, _info: Any) -> str | None:
        if created_at is None:
            return None
        return created_at.isoformat()

    @field_serializer("updated_at")
    def serialize_updated_at(self, updated_at: datetime | None, _info: Any) -> str | None:
        if updated_at is None:
            return None
        return updated_at.isoformat()


class PersistentDeletion(BaseModel):
    deleted_at: datetime | None = Field(default=None)
    is_deleted: bool = False

    @field_serializer("deleted_at")
    def serialize_dates(self, deleted_at: datetime | None, _info: Any) -> str | None:
        if deleted_at is None:
            return None
        return deleted_at.isoformat()


# -------------- token --------------
class Token(BaseModel):
    """Token schema."""

    access_token: str
    token_type: str


class TokenData(BaseModel):
    """Token data schema."""

    user_id: str
    exp: datetime | None = None
    type: str | None = None


class TokenPayload(BaseModel):
    """Token payload schema."""

    sub: int | None = None
    exp: datetime
    type: str


class Msg(BaseModel):
    """Message schema."""

    msg: str


class AuditableSchema(TimestampSchema, PersistentDeletion):
    """Base schema for auditable entities."""

    id: int | None = None

    model_config = {"from_attributes": True}


# -------------- pagination --------------
class PaginatedResponse(BaseModel):
    """Base schema for paginated responses."""

    items: list[Any]
    total: int
    page: int
    size: int
    pages: int

    @classmethod
    def create(
        cls,
        items: list[Any],
        total: int,
        page: int,
        size: int,
    ) -> "PaginatedResponse":
        """Create a paginated response."""
        pages = (total + size - 1) // size if size > 0 else 0
        return cls(items=items, total=total, page=page, size=size, pages=pages)


class PositionSchema(BaseModel):
    """Base schema for position data."""

    prev_position: str | None = None
    next_position: str | None = None

    @model_validator(mode="after")
    def _check_rank_order(cls, model: "PositionSchema") -> "PositionSchema":
        """Ensure that prev_position is less than next_position if both are provided."""
        if model.prev_position is not None and model.next_position is not None:
            prev = lexorank.parse(model.prev_position)
            nxt = lexorank.parse(model.next_position)
            if prev >= nxt:
                # pydantic converts ValueError into a ValidationError for you
                raise ValueError("prev_position must be less than next_position.")
        return model


# -------------- errors --------------


class ErrorCode(Enum):
    """Enumeration for error types."""

    SNAPSHOT_ERROR = "snapshot_error"


class ErrorDetail(BaseModel):
    """Error detail schema."""

    code: ErrorCode  # e.g., "missing_field", "invalid_format"
    message: str  # human-readable error


class HeadingItem(BaseModel):
    """Schema for heading item."""
    
    level: int = Field(..., ge=1, le=6)  # h1 to h6
    text: str = Field(..., min_length=1)
    position: int = Field(..., ge=0)  # Order in document


class ErrorMixin:
    """Mixin for error returning."""

    errors: list[ErrorDetail] = Field(default_factory=list)
