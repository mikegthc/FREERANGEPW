from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, JSON, Enum, DateTime
from sqlalchemy.orm import relationship
from ..core.db.base_model import Base
from .enums import PageType, PageStatus

class TrackedPage(Base):
    __tablename__ = "tracked_pages"
    id = Column(Integer, primary_key=True, index=True)
    brief_id = Column(Integer, ForeignKey("brief.id"), nullable=False)
    main_url = Column(String, nullable=False)
    language = Column(String, nullable=False)
    page_type = Column(Enum(PageType), nullable=False)
    status = Column(Enum(PageStatus), nullable=False)
    kpi_data = Column(JSON, nullable=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    is_deleted = Column(Boolean, default=False)

    # Relationships
    brief = relationship("app.models.seo.Brief", back_populates="tracked_pages")
    snapshots = relationship("PageSnapshot", back_populates="tracked_page", cascade="all, delete-orphan")
    performance_metrics = relationship("PerformanceMetrics", back_populates="tracked_page")
    placements = relationship("Placement", back_populates="tracked_page")
