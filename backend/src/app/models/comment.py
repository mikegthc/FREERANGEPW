from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import Base, AuditableMixin


class Comment(Base, AuditableMixin):
    """Comment model for briefs, sections, and tracked pages."""

    __tablename__ = "comment"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    brief_id: Mapped[Optional[int]] = mapped_column(ForeignKey("brief.id"), nullable=True, index=True)
    section_id: Mapped[Optional[int]] = mapped_column(ForeignKey("brief_section.id"), nullable=True, index=True)
    tracked_page_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tracked_page.id"), nullable=True, index=True)

    # Relationships
    user = relationship("User", back_populates="comments")
    brief = relationship("Brief", back_populates="comments")
    section = relationship("BriefSection", back_populates="comments")
    tracked_page = relationship("TrackedPage", back_populates="comments") 