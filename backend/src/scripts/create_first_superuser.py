"""Script to create first superuser and initialize tenants with admins."""
import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime, UTC

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from src.app.core.config import settings
from src.app.core.auth.password import get_password_hash
from src.app.core.db.database import async_session
from src.app.crud.crud_users import crud_users
from src.app.schemas.user import UserCreateInternal, UserUpdate
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.enums import TenantRole, UserRole
from sqlalchemy import text, select
from src.app.models.user import User

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration for tenants and their admins
TENANT_CONFIGS = [
    {
        "tenant": {
            "name": "Allianz Germany",
            "description": "Allianz Germany Operations",
            "domain": "allianz.de"
        },
        "admin": {
            "email": settings.ADMIN_EMAIL,  # Use the default admin email for Germany
            "password": settings.ADMIN_PASSWORD,
            "name": "Admin Germany",
            "username": "admin",
            "first_name": "Admin",
            "last_name": "Germany"
        }
    },
    {
        "tenant": {
            "name": "Allianz Australia",
            "description": "Allianz Australia Operations",
            "domain": "allianz.com.au"
        },
        "admin": {
            "email": "admin_aus@example.com",
            "password": settings.ADMIN_PASSWORD,
            "name": "Admin Australia",
            "username": "admin_aus",
            "first_name": "Admin",
            "last_name": "Australia"
        }
    },
    {
        "tenant": {
            "name": "Allianz Czech Republic",
            "description": "Allianz Czech Republic Operations",
            "domain": "allianz.cz"
        },
        "admin": {
            "email": "admin_cr@example.com",
            "password": settings.ADMIN_PASSWORD,
            "name": "Admin Czech Republic",
            "username": "admin_cr",
            "first_name": "Admin",
            "last_name": "Czech Republic"
        }
    },
    {
        "tenant": {
            "name": "Allianz Ireland",
            "description": "Allianz Ireland Operations",
            "domain": "allianz.ie"
        },
        "admin": {
            "email": "admin_irl@example.com",
            "password": settings.ADMIN_PASSWORD,
            "name": "Admin Ireland",
            "username": "admin_irl",
            "first_name": "Admin",
            "last_name": "Ireland"
        }
    }
]

async def cleanup_database(db):
    """Clean up the database by truncating all relevant tables."""
    try:
        # Disable foreign key checks temporarily
        await db.execute(text("SET CONSTRAINTS ALL DEFERRED"))
        
        # Truncate all relevant tables
        tables = ["tenant_users", "tenants", "users"]
        for table in tables:
            await db.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
        
        await db.commit()
        logger.info("Database cleaned up successfully")
    except Exception as e:
        logger.error(f"Error cleaning up database: {e}")
        raise

async def create_tenant(db, tenant_data: dict) -> Tenant:
    """Create a new tenant."""
    tenant = Tenant(
        name=tenant_data["name"],
        description=tenant_data["description"],
        domain=tenant_data.get("domain"),
        is_deleted=False
    )
    db.add(tenant)
    await db.flush()  # Flush to get the ID
    logger.info(f"Created tenant: {tenant.name} (ID: {tenant.id})")
    return tenant

async def create_tenant_user(db, user_id: int, tenant_id: int, role: str = TenantRole.ADMIN.value) -> TenantUser:
    """Create a tenant-user association."""
    now = datetime.now(UTC)
    tenant_user = TenantUser(
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
        created_at=now,
        updated_at=now,
        is_deleted=False
    )
    db.add(tenant_user)
    await db.flush()  # Flush to ensure the association is created
    logger.info(f"Created tenant-user association: User {user_id} -> Tenant {tenant_id} with role {role}")
    return tenant_user

async def create_admin_user(db, admin_data: dict, is_superuser: bool = False):
    """Create an admin user."""
    now = datetime.now(UTC)
    # Check if user exists
    user = await crud_users.get_by_email(db=db, email=admin_data["email"])
    if user:
        # Update existing user
        update_data = UserUpdate(
            is_superuser=is_superuser,
            first_name=admin_data["first_name"],
            last_name=admin_data["last_name"]
        )
        user = await crud_users.update(db=db, db_obj=user, obj_in=update_data)
        logger.info(f"Updated user {user.email}")
    else:
        # Create new user
        if is_superuser:
            user_in = UserCreateInternal(
                email=admin_data["email"],
                name=admin_data["name"],
                username=admin_data["username"],
                first_name=admin_data["first_name"],
                last_name=admin_data["last_name"],
                hashed_password=get_password_hash(admin_data["password"]),
                is_active=True,
                is_superuser=is_superuser,
                created_at=now,
                updated_at=now
            )
            user = await crud_users.create_superuser(db=db, obj_in=user_in)
        else:
            # Create regular admin user directly
            user = User(
                email=admin_data["email"],
                username=admin_data["username"],
                name=admin_data["name"],
                first_name=admin_data["first_name"],
                last_name=admin_data["last_name"],
                hashed_password=get_password_hash(admin_data["password"]),
                is_active=True,
                is_superuser=is_superuser,
                role=UserRole.ADMIN,
                created_at=now,
                updated_at=now
            )
            db.add(user)
            await db.flush()  # Flush to get the ID
        
        logger.info(f"Created user: {user.email} (ID: {user.id})")
    
    return user

async def initialize_tenants_and_admins() -> None:
    """Create tenants and their admin users."""
    try:
        async with async_session() as db:
            result = await db.execute(
                select(User).where(User.is_superuser == True)
            )
            superuser = result.scalars().first()
            
            if superuser:
                logger.info("Superuser already exists. Skipping initialization.")
                return
            
            logger.info("No superuser found. Initializing tenants and admins...")
            
            # First clean up the database
            await cleanup_database(db)

            # Create the superuser (German admin)
            superuser = await create_admin_user(
                db, 
                TENANT_CONFIGS[0]["admin"],
                is_superuser=True
            )
            await db.commit()  # Commit superuser creation first
            
            # Now create tenants and other admins
            async with db.begin():
                # Create each tenant and its admin
                for config in TENANT_CONFIGS:
                    # Create tenant
                    tenant = await create_tenant(
                        db,
                        config["tenant"]
                    )
                    
                    # Create admin user if not the superuser
                    if config["admin"]["email"] != settings.ADMIN_EMAIL:
                        admin = await create_admin_user(
                            db,
                            config["admin"],
                            is_superuser=False
                        )
                    else:
                        admin = superuser
                    
                    # Create tenant-user association
                    await create_tenant_user(
                        db,
                        user_id=admin.id,
                        tenant_id=tenant.id,
                        role=TenantRole.ADMIN.value
                    )
                
                logger.info("Successfully initialized all tenants and admins")
                
    except Exception as e:
        logger.error(f"Error initializing tenants and admins: {e}")
        raise

def main() -> None:
    """Run script."""
    try:
        asyncio.run(initialize_tenants_and_admins())
    except Exception as e:
        logger.error(f"Error: {e}")
        raise

if __name__ == "__main__":
    main()
