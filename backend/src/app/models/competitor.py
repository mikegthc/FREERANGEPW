"""Competitor models."""

from typing import Any

from sqlalchemy import JSON, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from src.app.core.db.base_model import Base


class CompetitorPage(Base):
    """Model for competitor pages found in SERP results."""

    __tablename__ = "competitor_pages"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2048), unique=True, index=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    page_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
