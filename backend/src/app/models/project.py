from sqlalchemy import String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Project(Base):
    """Project model for grouping tracked pages."""

    __tablename__ = "project"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(1000), nullable=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)

    # Relationships
    tenant = relationship("Tenant", back_populates="projects")
    tracked_pages = relationship("TrackedPage", back_populates="project")
    serp_queries = relationship("SerpQuery", back_populates="project") 