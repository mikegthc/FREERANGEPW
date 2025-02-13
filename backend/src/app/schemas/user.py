from typing import Optional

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
    hashed_password: str


class UserUpdate(BaseModel):
    """Schema for updating a user."""
    email: Optional[EmailStr] = None
    username: Optional[str] = None
    name: Optional[str] = None
    password: Optional[str] = None
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None


class UserInDB(UserBase, AuditableSchema):
    """Schema for User model in database."""
    id: int
    hashed_password: str

    class Config:
        """Pydantic config."""
        from_attributes = True


class UserRead(UserBase):
    """Schema for reading a user."""
    id: int

    class Config:
        """Pydantic config."""
        from_attributes = True
