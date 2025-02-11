from sqlalchemy import String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class SerpQuery(Base):
    """SERP Query model for tracking search engine results."""

    __tablename__ = "serp_query"

    id: Mapped[int] = mapped_column(primary_key=True)
    query: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(1000), nullable=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"), index=True)

    # Relationships
    project: Mapped["Project"] = relationship(back_populates="serp_queries") 