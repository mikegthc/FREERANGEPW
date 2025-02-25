"""Base schemas."""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class BaseSchema(BaseModel):
    """Base schema for all models."""

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = {
        "from_attributes": True
    }
