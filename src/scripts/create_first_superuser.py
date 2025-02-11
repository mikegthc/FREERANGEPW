"""Script to create first superuser."""
import asyncio
import logging

from app.core.config import settings
from app.crud.crud_user import crud_user
from app.schemas.user import UserCreate

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_first_superuser() -> None:
    """Create first superuser."""
    try:
        user_in = UserCreate(
            email=settings.FIRST_SUPERUSER_EMAIL,
            password=settings.FIRST_SUPERUSER_PASSWORD,
            is_superuser=True,
        )
        user = await crud_user.create(obj_in=user_in)
        logger.info(f"Superuser {user.email} created successfully")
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
