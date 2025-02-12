from typing import Annotated, Any, List

from fastapi import APIRouter, Depends, Request, status
from fastcrud.paginated import PaginatedListResponse, compute_offset, paginated_response
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.dependencies import get_current_superuser, get_current_user, get_db
from src.app.core.auth.password import get_password_hash
from src.app.core.exceptions.http_exceptions import DuplicateValueException, ForbiddenException, NotFoundException
from src.app.core.security import blacklist_token, oauth2_scheme
from src.app.crud.crud_rate_limit import crud_rate_limits
from src.app.crud.crud_tier import crud_tiers
from src.app.crud import crud_users
from src.app.models.tier import Tier
from src.app.schemas.tier import TierRead
from src.app.schemas.user import UserCreate, UserCreateInternal, UserRead, UserTierUpdate, UserUpdate

router = APIRouter(tags=["users"])


@router.post("/user", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def write_user(
    request: Request, user: UserCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> UserRead:
    email_row = await crud_users.exists(db=db, email=user.email)
    if email_row:
        raise DuplicateValueException("Email is already registered")

    username_row = await crud_users.exists(db=db, username=user.username)
    if username_row:
        raise DuplicateValueException("Username not available")

    user_internal_dict = user.model_dump()
    user_internal_dict["hashed_password"] = get_password_hash(password=user_internal_dict["password"])
    del user_internal_dict["password"]

    user_internal = UserCreateInternal(**user_internal_dict)
    created_user: UserRead = await crud_users.create(db=db, object=user_internal)
    return created_user


@router.get("/users", response_model=List[dict])
async def read_users(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: dict = Depends(get_current_superuser),
    page: int = 1,
    items_per_page: int = 10,
) -> List[dict]:
    """Get all users."""
    skip = (page - 1) * items_per_page
    return await crud_users.get_multi(db=db, skip=skip, limit=items_per_page)


@router.get("/users/me")
async def read_users_me(
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Get current user."""
    return current_user


@router.get("/users/{username}")
async def read_user(
    request: Request,
    username: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Get a user by username."""
    return await crud_users.get_by_username(db=db, username=username)


@router.put("/users/me")
async def update_user_me(
    request: Request,
    user: UserUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Update current user."""
    user_data = user.model_dump(exclude_unset=True)
    if "password" in user_data:
        user_data["hashed_password"] = get_password_hash(user_data.pop("password"))
    return await crud_users.update(db=db, db_obj=current_user, obj_in=user_data)


@router.put("/users/{username}")
async def update_user(
    request: Request,
    username: str,
    user: UserUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: dict = Depends(get_current_superuser),
) -> dict:
    """Update a user."""
    db_user = await crud_users.get_by_username(db=db, username=username)
    user_data = user.model_dump(exclude_unset=True)
    if "password" in user_data:
        user_data["hashed_password"] = get_password_hash(user_data.pop("password"))
    return await crud_users.update(db=db, db_obj=db_user, obj_in=user_data)


@router.delete("/users/{username}")
async def delete_user(
    request: Request,
    username: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: dict = Depends(get_current_superuser),
) -> dict[str, str]:
    """Delete a user."""
    db_user = await crud_users.get_by_username(db=db, username=username)
    await crud_users.delete(db=db, id=db_user["id"])
    return {"message": "User deleted successfully"}


@router.delete("/db_user/{username}", dependencies=[Depends(get_current_superuser)])
async def erase_db_user(
    request: Request,
    username: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    token: str = Depends(oauth2_scheme),
) -> dict[str, str]:
    db_user = await crud_users.exists(db=db, username=username)
    if not db_user:
        raise NotFoundException("User not found")

    await crud_users.db_delete(db=db, username=username)
    await blacklist_token(token=token, db=db)
    return {"message": "User deleted from the database"}


@router.get("/user/{username}/rate_limits", dependencies=[Depends(get_current_superuser)])
async def read_user_rate_limits(
    request: Request, username: str, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict[str, Any]:
    db_user: dict | None = await crud_users.get(db=db, username=username, schema_to_select=UserRead)
    if db_user is None:
        raise NotFoundException("User not found")

    if db_user["tier_id"] is None:
        db_user["tier_rate_limits"] = []
        return db_user

    db_tier = await crud_tiers.get(db=db, id=db_user["tier_id"])
    if db_tier is None:
        raise NotFoundException("Tier not found")

    db_rate_limits = await crud_rate_limits.get_multi(db=db, tier_id=db_tier["id"])

    db_user["tier_rate_limits"] = db_rate_limits["data"]

    return db_user


@router.get("/user/{username}/tier")
async def read_user_tier(
    request: Request, username: str, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict | None:
    db_user = await crud_users.get(db=db, username=username, schema_to_select=UserRead)
    if db_user is None:
        raise NotFoundException("User not found")

    db_tier = await crud_tiers.exists(db=db, id=db_user["tier_id"])
    if not db_tier:
        raise NotFoundException("Tier not found")

    joined: dict = await crud_users.get_joined(
        db=db,
        join_model=Tier,
        join_prefix="tier_",
        schema_to_select=UserRead,
        join_schema_to_select=TierRead,
        username=username,
    )

    return joined


@router.patch("/user/{username}/tier", dependencies=[Depends(get_current_superuser)])
async def patch_user_tier(
    request: Request, username: str, values: UserTierUpdate, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict[str, str]:
    db_user = await crud_users.get(db=db, username=username, schema_to_select=UserRead)
    if db_user is None:
        raise NotFoundException("User not found")

    db_tier = await crud_tiers.get(db=db, id=values.tier_id)
    if db_tier is None:
        raise NotFoundException("Tier not found")

    await crud_users.update(db=db, object=values, username=username)
    return {"message": f"User {db_user['name']} Tier updated"}
