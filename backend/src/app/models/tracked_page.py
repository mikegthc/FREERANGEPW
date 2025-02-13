from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, JSON, Enum as SQLAlchemyEnum, DateTime
from sqlalchemy.orm import relationship
from ..core.db.base_model import Base
from .enums import PageType, PageStatus, LanguageEnum


class TrackedPage(Base):
    __tablename__ = "tracked_pages"
    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    brief_id = Column(Integer, ForeignKey("brief.id", ondelete="SET NULL"), nullable=True)
    main_url = Column(String(255), nullable=False)
    language = Column(String(2), nullable=False)  # Store as string value
    page_type = Column(String(10), nullable=False)  # Store as string value
    status = Column(String(10), nullable=False)  # Store as string value
    kpi_data = Column(JSON, nullable=True)
    title = Column(String(255), nullable=True)
    description = Column(String(1000), nullable=True)
    is_deleted = Column(Boolean, default=False, nullable=False)

    # Relationships
    tenant = relationship("app.models.tenant.Tenant", back_populates="tracked_pages")
    brief = relationship("app.models.seo.Brief", back_populates="tracked_pages")
    snapshots = relationship("app.models.seo.PageSnapshot", back_populates="tracked_page", cascade="all, delete-orphan")
    performance_metrics = relationship("app.models.seo.PerformanceMetrics", back_populates="tracked_page")
    placements = relationship("app.models.seo.Placement", back_populates="tracked_page")
