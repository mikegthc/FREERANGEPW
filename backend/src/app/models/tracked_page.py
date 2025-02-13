"""TrackedPage model."""
from sqlalchemy import String, ForeignKey, Enum as SQLAlchemyEnum, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import Dict, List, Optional

from ..core.db.database import Base
from .enums import PageType, PageStatus


class TrackedPage(Base):
    """TrackedPage model for monitoring URLs."""

    __tablename__ = "tracked_page"
    __table_args__ = {'extend_existing': True}

    id: Mapped[int] = mapped_column(primary_key=True)
    brief_id: Mapped[Optional[int]] = mapped_column(ForeignKey("brief.id"), index=True, nullable=True)
    main_url: Mapped[str] = mapped_column(String(2048), index=True)
    language: Mapped[str] = mapped_column(String(10))  # e.g., 'en', 'de'
    page_type: Mapped[PageType] = mapped_column(SQLAlchemyEnum(PageType))
    status: Mapped[PageStatus] = mapped_column(
        SQLAlchemyEnum(PageStatus), default=PageStatus.DRAFT
    )
    kpi_data: Mapped[Dict | None] = mapped_column(JSON, nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("user.id"), nullable=True)
    updated_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("user.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), nullable=False)

    # Relationships
    brief = relationship("Brief", back_populates="tracked_page")
    snapshots: Mapped[List["PageSnapshot"]] = relationship(back_populates="tracked_page", cascade="all, delete-orphan")
    performance_metrics: Mapped[List["PerformanceMetrics"]] = relationship(back_populates="tracked_page", cascade="all, delete-orphan")
    tenant = relationship("Tenant", back_populates="tracked_pages")
    placements = relationship("Placement", back_populates="tracked_page")