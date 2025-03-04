"""Script to test authentication with superuser."""
import asyncio
import logging
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from app.core.config import settings
from app.core.db.database import async_session
from app.crud.crud_users import crud_users

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def test_superuser_auth() -> None:
    """Test superuser authentication."""
    try:
        async with async_session() as db:
            # Try to authenticate with superuser credentials
            user = await crud_users.authenticate(
                db=db,
                email=settings.ADMIN_EMAIL,
                password=settings.ADMIN_PASSWORD
            )
            
            if user:
                logger.info(f"✅ Authentication successful!")
                logger.info(f"User details:")
                logger.info(f"  - Email: {user.email}")
                logger.info(f"  - Username: {user.username}")
                logger.info(f"  - Is Superuser: {user.is_superuser}")
                logger.info(f"  - Role: {user.role}")
            else:
                logger.error("❌ Authentication failed!")
                logger.error("Please check if:")
                logger.error("1. The database is running and accessible")
                logger.error("2. The superuser exists in the database")
                logger.error("3. The credentials in .env are correct")
    except Exception as e:
        logger.error(f"Error testing authentication: {e}")
        raise


def main() -> None:
    """Run script."""
    try:
        asyncio.run(test_superuser_auth())
    except Exception as e:
        logger.error(f"Error: {e}")
        raise


if __name__ == "__main__":
    main() 