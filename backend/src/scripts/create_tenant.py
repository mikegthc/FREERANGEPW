"""
Script to create a new tenant (or team) in the database.

Usage:
    python -m src.scripts.create_tenant -D <domain> -n <name> -d <description>

Example:
    python -m src.scripts.create_tenant -D "mycompany.com" -n "My Company" -d "My Company Information"
"""
import asyncio
import argparse
import sys
import os
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime, UTC
from src.app.models.tenant import Tenant

# Create a direct database connection without importing from config.py
DB_USER = os.environ.get("POSTGRES_USER", "postgres")
DB_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "postgres")
DB_HOST = os.environ.get("POSTGRES_HOST", "localhost")
DB_PORT = os.environ.get("POSTGRES_PORT", "5432")
DB_NAME = os.environ.get("POSTGRES_DB", "ai_marketing_suite")
DATABASE_URI = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine = create_async_engine(DATABASE_URI)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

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


def validate_domain(domain: str) -> bool:
    """Validate domain format using a simple regex."""
    domain_pattern = r'^([a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$'
    return bool(re.match(domain_pattern, domain))


async def main(name: str, description: str, domain: str) -> None:
    """Create a new tenant with the provided details."""
    try:
        async with async_session() as db:
            async with db.begin():
                await create_tenant(db, {
                    "name": name,
                    "description": description,
                    "domain": domain
                })
    except Exception as e:
        print(f"Error creating tenant: {e}")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog='CreateTenant v0.1',
        description="Create a new tenant (team) in the database"
    )
    parser.add_argument("-n", "--name",         required=True, help="Name of the tenant")
    parser.add_argument("-d", "--description",  required=True, help="Short description of the tenant")
    parser.add_argument("-D", "--domain",       required=True, help="Domain of the tenant (will be converted to lowercase)")
    args = parser.parse_args()
    
    # Validate domain format
    if not validate_domain(args.domain):
        print(f"Error: Invalid domain format: '{args.domain}'. Domain must be in a valid format (e.g., example.com)")
        sys.exit(1)

    try:
        asyncio.run(main(args.name.strip(), args.description.strip(), args.domain.strip()))
    except Exception as e:
        print(f"Failed to create tenant: {e}")
        sys.exit(1)
