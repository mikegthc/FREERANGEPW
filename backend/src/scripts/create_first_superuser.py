"""Script to create first superuser."""
import asyncio
import logging

from src.app.core.config import settings
from src.app.core.security import get_password_hash
from src.app.core.db.database import local_session
from src.app.crud.crud_users import crud_users
from src.app.schemas.user import UserCreateInternal, UserUpdate

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_first_superuser() -> None:
    """Create first superuser."""
    try:
        async with local_session() as db:
            # Check if user exists
            user = await crud_users.get(db=db, email=settings.ADMIN_EMAIL)
            if user:
                # Update existing user
                update_data = {"is_superuser": True}
                await crud_users.update(db=db, id=user["id"], object=update_data)
                logger.info(f"User {user['email']} updated to superuser")
            else:
                # Create new user
                user_in = UserCreateInternal(
                    email=settings.ADMIN_EMAIL,
                    hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
                    name=settings.ADMIN_NAME,
                    username=settings.ADMIN_USERNAME,
                )
                user = await crud_users.create(db=db, object=user_in)
                # Update to superuser
                update_data = {"is_superuser": True}
                await crud_users.update(db=db, id=user["id"], object=update_data)
                logger.info(f"Superuser {user['email']} created successfully")
    except Exception as e:
        logger.error(f"Error creating superuser: {e}")
        raise


def main() -> None:
    """Run script."""
    try:
        asyncio.run(create_first_superuser())
    except Exception as e:
        logger.error(f"Error: {e}")
        raise


if __name__ == "__main__":
    main()
