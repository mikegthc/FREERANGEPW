from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import JSON, Boolean, ForeignKey, String
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.base_model import Base
from .enums import LanguageEnum, PageStatus, PageType

if TYPE_CHECKING:
    from .seo import Brief, Document, PageSnapshot, PerformanceMetrics, Placement
    from .tenant import Tenant


class TrackedPage(Base):
    __tablename__ = "tracked_pages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    main_url: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[LanguageEnum] = mapped_column(SQLAlchemyEnum(LanguageEnum, postgresql_enum=True), nullable=False)
    page_type: Mapped[PageType] = mapped_column(SQLAlchemyEnum(PageType, postgresql_enum=True), nullable=False)
    status: Mapped[PageStatus] = mapped_column(SQLAlchemyEnum(PageStatus, postgresql_enum=True), nullable=False)
    kpi_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # AI-generated insights for this tracked page
    ai_insights: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
        default=None,
        comment="Store AI-based SEO insights for this page, e.g., { language: 'en', summary: '...', analysis: {...} }",
    )

    # Relationships
    tenant: Mapped["Tenant"] = relationship("app.models.tenant.Tenant", back_populates="tracked_pages")
    document: Mapped["Document"] = relationship("app.models.seo.Document", foreign_keys=[document_id])
    snapshots: Mapped[list["PageSnapshot"]] = relationship(
        "app.models.seo.PageSnapshot", back_populates="tracked_page", cascade="all, delete-orphan"
    )
    performance_metrics: Mapped["PerformanceMetrics"] = relationship(
        "app.models.seo.PerformanceMetrics", back_populates="tracked_page"
    )
    placements: Mapped[list["Placement"]] = relationship("app.models.seo.Placement", back_populates="tracked_page")

    def __str__(self) -> str:
        return f"{self.main_url} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()
    
    # Convenience property to access brief when document is a Brief
    @property
    def brief(self) -> "Brief | None":
        """Get the brief if the document is of type Brief."""
        from .enums import PageStatus, PageType
        from .seo import DocumentType
        if self.document and hasattr(self.document, '__mapper_args__') and self.document.__mapper_args__.get('polymorphic_identity') == DocumentType.BRIEF:
            return self.document
        return None
