from typing import List
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db.database import Base
from app.models.tenant_user import tenant_user


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    username: Mapped[str] = mapped_column(unique=True, index=True)
    email: Mapped[str] = mapped_column(unique=True, index=True)
    hashed_password: Mapped[str]
    is_active: Mapped[bool] = mapped_column(default=True)
    is_superuser: Mapped[bool] = mapped_column(default=False)
    is_deleted: Mapped[bool] = mapped_column(default=False)

    tenants: Mapped[List["Tenant"]] = relationship(
        "Tenant",
        secondary=tenant_user,
        back_populates="users",
        lazy="selectin"
    )
