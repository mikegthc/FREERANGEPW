from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, JSON, Enum, DateTime
from sqlalchemy.orm import relationship
from ..core.db.base_model import Base
from .enums import PageType, PageStatus

class TrackedPage(Base):
    __tablename__ = "tracked_pages"
    id = Column(Integer, primary_key=True, index=True)
    brief_id = Column(Integer, ForeignKey("briefs.id"), nullable=False)
    main_url = Column(String, nullable=False)
    language = Column(String, nullable=False)
    page_type = Column(Enum(PageType), nullable=False)
    status = Column(Enum(PageStatus), nullable=False)
    kpi_data = Column(JSON, nullable=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    is_deleted = Column(Boolean, default=False)

    # Relationships
    brief = relationship("Brief", back_populates="tracked_pages")
    snapshots = relationship("PageSnapshot", back_populates="tracked_page", cascade="all, delete-orphan")

class PageSnapshot(Base):
    __tablename__ = "page_snapshots"
    id = Column(Integer, primary_key=True, index=True)
    tracked_page_id = Column(Integer, ForeignKey("tracked_pages.id"), nullable=False)
    scraped_at = Column(DateTime, nullable=False)
    raw_html = Column(String, nullable=False)
    page_metadata = Column(JSON, nullable=True)
    content_hash = Column(String, nullable=False)

    tracked_page = relationship("TrackedPage", back_populates="snapshots")
