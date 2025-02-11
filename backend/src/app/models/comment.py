from sqlalchemy import String, Text, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import Base


class Comment(Base):
    """Polymorphic comment model."""

    __tablename__ = "comment"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(50))  # 'brief', 'section', etc.
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    text: Mapped[str] = mapped_column(Text)

    # Relationships
    user = relationship("User", back_populates="comments")
    brief = relationship(
        "Brief",
        primaryjoin="and_(Comment.target_type=='brief', "
        "Comment.target_id==Brief.id)",
        back_populates="comments",
    )
    section = relationship(
        "BriefSection",
        primaryjoin="and_(Comment.target_type=='section', "
        "Comment.target_id==BriefSection.id)",
        back_populates="comments",
    )
    tracked_page = relationship(
        "TrackedPage",
        primaryjoin="and_(Comment.target_type=='tracked_page', "
        "Comment.target_id==TrackedPage.id)",
        back_populates="comments",
    ) 