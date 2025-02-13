#!/usr/bin/env python3
"""Reset database script."""
import logging
import subprocess
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from src.app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def terminate_db_connections():
    """Terminate all connections to the database."""
    try:
        subprocess.run(
            [
                "psql",
                "-U",
                "postgres",
                "-c",
                f"SELECT pg_terminate_backend(pg_stat_activity.pid) FROM pg_stat_activity WHERE pg_stat_activity.datname = '{settings.POSTGRES_DB}' AND pid <> pg_backend_pid();",
            ],
            check=True,
            capture_output=True,
        )
        logger.info("Terminated existing database connections")
    except subprocess.CalledProcessError as e:
        logger.warning(f"Error terminating connections: {e}")

def reset_postgres_db():
    """Reset PostgreSQL database."""
    logger.info("Step 1: Resetting PostgreSQL database...")
    
    try:
        # First terminate existing connections
        terminate_db_connections()
        
        # Drop database if exists
        subprocess.run(
            ["psql", "-U", "postgres", "-c", f"DROP DATABASE IF EXISTS {settings.POSTGRES_DB};"],
            check=True,
        )
        
        # Create database
        subprocess.run(
            ["psql", "-U", "postgres", "-c", f"CREATE DATABASE {settings.POSTGRES_DB};"],
            check=True,
        )
        logger.info("PostgreSQL database reset successful")
    except subprocess.CalledProcessError as e:
        logger.error(f"Error resetting PostgreSQL database: {e}")
        raise

def reset_migration_files():
    """Reset migration files."""
    logger.info("Step 2: Resetting migration files...")
    try:
        migrations_dir = Path(__file__).parent.parent.parent / "migrations" / "versions"
        if migrations_dir.exists():
            for file in migrations_dir.glob("*.py"):
                if file.name != "__init__.py":
                    file.unlink()
        logger.info("Migration files reset successful")
    except Exception as e:
        logger.error(f"Error resetting migration files: {e}")
        raise

def reset_database_tables():
    """Reset database tables."""
    logger.info("Step 3: Resetting database tables...")
    try:
        # Import models to ensure they are registered with SQLAlchemy
        from src.app.models import (
            User,
            Tenant,
            Project,
            TrackedPage,
            Brief,
            BriefSection,
            Keyword,
            BriefKeyword,
            PageSnapshot,
            PerformanceMetrics,
            SerpQuery,
            SerpEntry,
            SnapshotHeading,
            Placement,
        )
        logger.info("Database tables reset successful")
    except Exception as e:
        logger.error(f"Error resetting database tables: {e}")
        raise

def create_initial_migration():
    """Create initial migration."""
    logger.info("Step 4: Creating initial migration...")
    try:
        subprocess.run(
            ["alembic", "revision", "--autogenerate", "-m", "initial"],
            check=True,
        )
        subprocess.run(["alembic", "upgrade", "head"], check=True)
        logger.info("Initial migration created and applied successfully")
    except subprocess.CalledProcessError as e:
        logger.error(f"Error creating initial migration: {e}")
        raise

def main():
    """Main function."""
    try:
        reset_postgres_db()
        reset_migration_files()
        reset_database_tables()
        create_initial_migration()
    except Exception as e:
        logger.error(f"Error: {e}")
        raise

if __name__ == "__main__":
    main()