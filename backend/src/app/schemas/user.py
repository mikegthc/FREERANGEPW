from pydantic import BaseModel, EmailStr

from ..core.schemas import AuditableSchema


class UserBase(BaseModel):
    """Base schema for User model."""

    email: EmailStr
    username: str
    name: str
    is_active: bool = True
    is_superuser: bool = False


class UserCreate(UserBase):
    """Schema for creating a new user."""

    password: str


class UserCreateInternal(UserBase):
    """Schema for creating a new user internally."""
    first_name: str | None = None
    last_name: str | None = None
    hashed_password: str


class UserUpdate(BaseModel):
    """Schema for updating a user."""

    email: EmailStr | None = None
    username: str | None = None
    name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    password: str | None = None
    is_active: bool | None = None
    is_superuser: bool | None = None


class UserInDB(UserBase, AuditableSchema):
    """Schema for User model in database."""

    id: int
    hashed_password: str

    model_config = {"from_attributes": True}


class UserRead(UserBase):
    """Schema for reading a user."""

    id: int

    model_config = {"from_attributes": True}
