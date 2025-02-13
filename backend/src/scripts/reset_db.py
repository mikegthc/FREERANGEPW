#!/usr/bin/env python3
"""Reset database script."""
import asyncio
import logging
import os
import sys
import shutil
from pathlib import Path

# Add src directory to Python path
src_path = str(Path(__file__).parent.parent)
sys.path.insert(0, src_path)

from sqlalchemy import text

from src.app.core.db.database import engine, Base

logger = logging.getLogger(__name__)


async def reset_database() -> None:
    """Reset database."""
    try:
        async with engine.begin() as conn:
            # Drop all tables
            await conn.run_sync(Base.metadata.drop_all)
            
            # Create all tables
            await conn.run_sync(Base.metadata.create_all)
            
        logger.info("Database reset complete.")
    except Exception as e:
        logger.error(f"Error resetting database: {e}")
        raise


def reset_migrations():
    """Remove all migration versions except env.py and README"""
    migrations_dir = Path(__file__).parent.parent.parent / "migrations" / "versions"
    print(f"Cleaning migrations directory: {migrations_dir}")
    
    # Remove all .py files in versions directory
    for file in migrations_dir.glob("*.py"):
        if file.name not in ["env.py", "README"]:
            print(f"Removing migration: {file}")
            file.unlink()

    print("All migrations cleaned successfully!")


async def main():
    """Main function to reset everything"""
    print("Starting database reset process...")
    
    # Reset database
    await reset_database()
    
    # Reset migrations
    reset_migrations()
    
    print("Database and migrations have been reset successfully!")
    print("Next steps:")
    print("1. Run 'alembic revision --autogenerate -m \"initial\"' to create new migration")
    print("2. Run 'alembic upgrade head' to apply the migration")
    print("3. Run the create_first_superuser script to create initial admin user")


if __name__ == "__main__":
    asyncio.run(main()) 