#!/usr/bin/env python3
"""Script to reset database."""
import asyncio
import logging
import subprocess
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from src.app.core.config import settings
from src.app.core.db.base_model import Base
from src.app.core.db.database import engine, async_session

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def reset_postgres_db() -> None:
    """Drop and recreate the PostgreSQL database."""
    try:
        # Drop the database if it exists
        subprocess.run(
            ["psql", "-U", "postgres", "-c", "DROP DATABASE IF EXISTS ai_marketing_suite;"],
            check=True
        )
        
        # Create a new database
        subprocess.run(
            ["psql", "-U", "postgres", "-c", "CREATE DATABASE ai_marketing_suite;"],
            check=True
        )
        
        logger.info("PostgreSQL database reset successful")
    except subprocess.CalledProcessError as e:
        logger.error(f"Error resetting PostgreSQL database: {e}")
        raise


def reset_migrations() -> None:
    """Reset and recreate migration files."""
    try:
        migrations_dir = Path(__file__).parent.parent.parent / "migrations" / "versions"
        
        # Create migrations directory if it doesn't exist
        migrations_dir.mkdir(parents=True, exist_ok=True)
        
        # Remove all existing migration files
        for file in migrations_dir.glob("*.py"):
            if file.name not in ["__init__.py"]:
                file.unlink()
        
        logger.info("Migration files reset successful")
    except Exception as e:
        logger.error(f"Error resetting migration files: {e}")
        raise


async def reset_database() -> None:
    """Reset database tables."""
    try:
        async with engine.begin() as conn:
            # Drop all tables
            await conn.run_sync(Base.metadata.drop_all)
            
            # Create all tables
            await conn.run_sync(Base.metadata.create_all)
            
        logger.info("Database tables reset successful")
    except Exception as e:
        logger.error(f"Error resetting database tables: {e}")
        raise


def create_initial_migration() -> None:
    """Create and apply initial migration."""
    try:
        # Create initial migration
        subprocess.run(
            ["poetry", "run", "alembic", "revision", "--autogenerate", "-m", "initial"],
            check=True
        )
        
        # Apply migration
        subprocess.run(
            ["poetry", "run", "alembic", "upgrade", "head"],
            check=True
        )
        
        logger.info("Initial migration created and applied successfully")
    except subprocess.CalledProcessError as e:
        logger.error(f"Error creating initial migration: {e}")
        raise


def main() -> None:
    """Run script."""
    try:
        # Step 1: Reset PostgreSQL database
        logger.info("Step 1: Resetting PostgreSQL database...")
        reset_postgres_db()
        
        # Step 2: Reset migration files
        logger.info("Step 2: Resetting migration files...")
        reset_migrations()
        
        # Step 3: Reset database tables
        logger.info("Step 3: Resetting database tables...")
        asyncio.run(reset_database())
        
        # Step 4: Create and apply initial migration
        logger.info("Step 4: Creating initial migration...")
        create_initial_migration()
        
        logger.info("✅ Database reset complete")
    except Exception as e:
        logger.error(f"Error: {e}")
        raise


if __name__ == "__main__":
    main() 