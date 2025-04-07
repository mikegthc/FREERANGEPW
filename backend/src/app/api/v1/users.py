from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user, get_current_active_superuser
from src.app.core.exceptions.http_exceptions import NotFoundException
from src.app.crud import crud_users
from src.app.models.user import User
from src.app.schemas.user import UserCreate, UserCreateInternal, UserRead, UserUpdate

router = APIRouter(tags=["users"])


@router.post("/", response_model=UserRead)
async def create_user(
    request: Request, user: UserCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> Any:
    """Create new user."""
    user_in = UserCreateInternal(**user.model_dump())
    return await crud_users.create(db=db, obj_in=user_in)


@router.get("/", response_model=list[UserRead])
async def read_users(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    skip: int = 0,
    items_per_page: int = 100,
) -> Any:
    """Retrieve users."""
    return await crud_users.get_multi(db=db, skip=skip, limit=items_per_page)


@router.get("/me", response_model=UserRead)
async def read_user_me(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> Any:
    """Get current user."""
    return current_user


@router.get("/{username}", response_model=UserRead)
async def read_user_by_username(
    request: Request, username: str, db: Annotated[AsyncSession, Depends(get_db)]
) -> Any:
    """Get a specific user by username."""
    user = await crud_users.get_by_username(db=db, username=username)
    if not user:
        raise NotFoundException(detail=f"User {username} not found")
    return user


@router.put("/{username}", response_model=UserRead)
async def update_user(
    request: Request,
    username: str,
    user_in: UserUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> Any:
    """Update a user."""
    user = await crud_users.get_by_username(db=db, username=username)
    if not user:
        raise NotFoundException(detail=f"User {username} not found")
    return await crud_users.update(db=db, db_obj=user, obj_in=user_in)


@router.delete("/{username}")
async def delete_user(
    request: Request,
    username: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_active_superuser)],
) -> Any:
    """Delete a user."""
    user = await crud_users.get_by_username(db=db, username=username)
    if not user:
        raise NotFoundException(detail=f"User {username} not found")
    await crud_users.delete(db=db, id=user.id)
    return {"message": f"User {username} deleted successfully"}
