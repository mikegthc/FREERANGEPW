"""Script to create a new tenant in the database."""
import asyncio
import argparse
import sys
import os

from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import datetime, UTC

# Create a direct database connection without importing from config.py
DB_USER = os.environ.get("POSTGRES_USER", "postgres")
DB_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "postgres")
DB_HOST = os.environ.get("POSTGRES_HOST", "localhost")
DB_PORT = os.environ.get("POSTGRES_PORT", "5432")
DB_NAME = os.environ.get("POSTGRES_DB", "ai_marketing_suite")

# Create the database URI
DATABASE_URI = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Create engine and session
engine = create_async_engine(DATABASE_URI)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# Create base class for models
Base = declarative_base()

# Define Tenant model directly
class Tenant(Base):
    """Tenant model."""
    __tablename__ = "tenants"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    domain = Column(String, nullable=True)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))

async def create_tenant(db, tenant_data: dict) -> Tenant:
    """Create a new tenant."""
    if tenant_data.get("domain"):
        tenant_data["domain"] = tenant_data["domain"].lower()

    tenant = Tenant(
        name=tenant_data["name"],
        description=tenant_data["description"],
        domain=tenant_data["domain"],
        is_deleted=False
    )

    # Check if the domain already exists
    query = select(Tenant).where(Tenant.domain == tenant_data["domain"])
    result = await db.execute(query)
    existing_tenant = result.scalars().first()
        
    if existing_tenant:
        existing_tenant.name = tenant_data["name"]
        existing_tenant.description = tenant_data["description"]
        existing_tenant.is_deleted = False
        existing_tenant.updated_at = datetime.now(UTC)
        await db.commit()
        print(f"Updated existing tenant with ID {existing_tenant.id}: '{existing_tenant.name}' (domain='{existing_tenant.domain}', description='{existing_tenant.description}')");
    else:
        db.add(tenant)
        print(f"Created new tenant with ID {tenant.id}: '{tenant.name}' (domain='{tenant.domain}', description='{tenant.description}')");


    await db.flush()  # Flush to get the ID
    return tenant


async def main(name: str, description: str, domain: str) -> None:
    """Create a new tenant with the provided details."""
    try:
        async with async_session() as db:
            async with db.begin():
                tenant_data = {
                    "name": name,
                    "description": description,
                    "domain": domain
                }
                
                # Create the tenant
                await create_tenant(db, tenant_data)
    except Exception as e:
        print(f"Error creating tenant: {e}")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a new tenant in the database")
    parser.add_argument("--name", required=True, help="Name of the tenant")
    parser.add_argument("--description", required=True, help="Description of the tenant")
    parser.add_argument("--domain", required=True, help="Domain of the tenant (will be converted to lowercase)")
    
    args = parser.parse_args()
    
    try:
        asyncio.run(main(args.name, args.description, args.domain))
    except Exception as e:
        print(f"Failed to create tenant: {e}")
        sys.exit(1)
