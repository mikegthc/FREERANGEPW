from enum import Enum
from sqlalchemy import String, ForeignKey, Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class PageStatus(str, Enum):
    """Page status enumeration."""
    ACTIVE = "active"
    ARCHIVED = "archived"
    DRAFT = "draft"


class PageType(str, Enum):
    """Page type enumeration."""
    PRODUCT = "product"
    CATEGORY = "category"
    BLOG = "blog"
    LANDING = "landing"
    OTHER = "other"


class TrackedPage(Base):
    """TrackedPage model for monitoring URLs."""

    __tablename__ = "tracked_page"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"), index=True)
    main_url: Mapped[str] = mapped_column(String(2048), index=True)
    language: Mapped[str] = mapped_column(String(10))  # e.g., 'en', 'de'
    page_type: Mapped[PageType] = mapped_column(SQLAlchemyEnum(PageType))
    status: Mapped[PageStatus] = mapped_column(
        SQLAlchemyEnum(PageStatus), default=PageStatus.DRAFT
    )

    # Relationships
    project = relationship("Project", back_populates="tracked_pages")
    briefs = relationship("Brief", back_populates="tracked_page")
    snapshots = relationship("PageSnapshot", back_populates="tracked_page")
    performance_metrics = relationship("PerformanceMetrics", back_populates="tracked_page")
    comments = relationship(
        "Comment",
        primaryjoin="and_(Comment.target_type=='tracked_page', "
        "Comment.target_id==TrackedPage.id)",
        back_populates="tracked_page",
    ) 