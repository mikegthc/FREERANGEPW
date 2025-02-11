"""Script to create first superuser."""
import asyncio
import logging
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from app.core.config import settings
from app.core.auth.password import get_password_hash
from app.core.db.database import local_session
from app.crud.crud_users import crud_users
from app.schemas.user import UserCreateInternal, UserUpdate

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_first_superuser() -> None:
    """Create first superuser."""
    try:
        async with local_session() as db:
            # Check if user exists
            user = await crud_users.get_by_email(db=db, email=settings.ADMIN_EMAIL)
            if user:
                # Update existing user
                update_data = UserUpdate(is_superuser=True)
                user = await crud_users.update(db=db, db_obj=user, obj_in=update_data)
                logger.info(f"User {user.email} updated to superuser")
            else:
                # Create new user
                user_in = UserCreateInternal(
                    email=settings.ADMIN_EMAIL,
                    name="Admin User",
                    username="admin",
                    hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
                    is_active=True,
                    is_superuser=True,
                )
                user = await crud_users.create(db=db, object=user_in)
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
