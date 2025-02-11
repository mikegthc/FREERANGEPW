from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import Base


class Comment(Base):
    """Comment model with polymorphic associations."""

    __tablename__ = "comment"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    text: Mapped[str] = mapped_column(Text)

    # Polymorphic target fields
    brief_id: Mapped[int | None] = mapped_column(ForeignKey("brief.id"), nullable=True, index=True)
    section_id: Mapped[int | None] = mapped_column(ForeignKey("brief_section.id"), nullable=True, index=True)
    tracked_page_id: Mapped[int | None] = mapped_column(ForeignKey("tracked_page.id"), nullable=True, index=True)

    # Audit fields
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    is_deleted: Mapped[bool] = mapped_column(default=False, index=True)

    # Relationships
    user = relationship("User", back_populates="comments")
    brief = relationship("Brief", back_populates="comments")
    section = relationship("BriefSection", back_populates="comments")
    tracked_page = relationship("TrackedPage", back_populates="comments") 