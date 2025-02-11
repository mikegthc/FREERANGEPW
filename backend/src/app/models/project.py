from sqlalchemy import String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import List

from app.models.base import Base


class Project(Base):
    """Project model for grouping tracked pages."""

    __tablename__ = "project"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(1000), nullable=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="projects")
    tracked_pages: Mapped[List["TrackedPage"]] = relationship(back_populates="project")
    serp_queries: Mapped[List["SerpQuery"]] = relationship(back_populates="project") 