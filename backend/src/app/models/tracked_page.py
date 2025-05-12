from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, JSON, Enum as SQLAlchemyEnum, DateTime
from sqlalchemy.orm import relationship, Mapped, mapped_column
from ..core.db.base_model import Base
from .enums import PageType, PageStatus, LanguageEnum
from typing import Optional, Dict, Any


class TrackedPage(Base):
    __tablename__ = "tracked_pages"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    brief_id: Mapped[Optional[int]] = mapped_column(ForeignKey("brief.id", ondelete="SET NULL"), nullable=True)
    main_url: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[LanguageEnum] = mapped_column(SQLAlchemyEnum(LanguageEnum, postgresql_enum=True), nullable=False)
    page_type: Mapped[PageType] = mapped_column(SQLAlchemyEnum(PageType, postgresql_enum=True), nullable=False)
    status: Mapped[PageStatus] = mapped_column(SQLAlchemyEnum(PageStatus, postgresql_enum=True), nullable=False)
    kpi_data: Mapped[Optional[Dict]] = mapped_column(JSON, nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    
    # AI-generated insights for this tracked page
    ai_insights: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, 
        nullable=True, 
        default=None,
        comment="Store AI-based SEO insights for this page, e.g., { language: 'en', summary: '...', analysis: {...} }"
    )

    # Relationships
    tenant = relationship("app.models.tenant.Tenant", back_populates="tracked_pages")
    brief = relationship("app.models.seo.Brief", back_populates="tracked_pages")
    snapshots = relationship("app.models.seo.PageSnapshot", back_populates="tracked_page", cascade="all, delete-orphan")
    performance_metrics = relationship("app.models.seo.PerformanceMetrics", back_populates="tracked_page")
    placements = relationship("app.models.seo.Placement", back_populates="tracked_page")


    def __str__(self):
        return f"{self.main_url} ({self.id})"
        
    def __repr__(self):
        return self.__str__()