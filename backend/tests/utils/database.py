"""Database utilities for testing."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from src.app.core.config import Settings


class TestDatabase:
    """Manages test database lifecycle."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.database_name = settings.POSTGRES_DB
        self.admin_url = (
            f"postgresql+asyncpg://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}@"
            f"{settings.POSTGRES_SERVER}:{settings.POSTGRES_PORT}/postgres"
        )

    async def create_database(self) -> None:
        """Create the test database."""
        # Connect to postgres database to create test database
        admin_engine = create_async_engine(self.admin_url)

        async with admin_engine.connect() as conn:
            # Terminate existing connections to the database
            await conn.execute(text("COMMIT"))
            await conn.execute(
                text(
                    f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{self.database_name}' AND pid != pg_backend_pid()"
                )
            )

            # Drop database if exists
            await conn.execute(text(f"DROP DATABASE IF EXISTS {self.database_name}"))

            # Create new database
            await conn.execute(text(f"CREATE DATABASE {self.database_name}"))

        await admin_engine.dispose()

    def run_migrations(self) -> None:
        """Run Alembic migrations on test database."""
        # Get the backend directory path
        backend_dir = Path(__file__).parent.parent.parent
        alembic_ini_path = backend_dir / "alembic.ini"
        migrations_path = backend_dir / "migrations"

        # Create Alembic config
        alembic_cfg = Config(str(alembic_ini_path))

        # Override database URL for migrations
        db_url = str(self.settings.SQLALCHEMY_DATABASE_URI)
        alembic_cfg.set_main_option("sqlalchemy.url", db_url)

        # Set environment variables for migration
        alembic_cfg.set_section_option(
            alembic_cfg.config_ini_section,
            "script_location",
            str(migrations_path),
        )
        alembic_cfg.set_section_option(
            alembic_cfg.config_ini_section,
            "POSTGRES_SERVER",
            self.settings.POSTGRES_SERVER,
        )
        alembic_cfg.set_section_option(
            alembic_cfg.config_ini_section, "POSTGRES_USER", self.settings.POSTGRES_USER
        )
        alembic_cfg.set_section_option(
            alembic_cfg.config_ini_section,
            "POSTGRES_PASSWORD",
            self.settings.POSTGRES_PASSWORD,
        )
        alembic_cfg.set_section_option(
            alembic_cfg.config_ini_section, "POSTGRES_DB", self.settings.POSTGRES_DB
        )

        # Run migrations
        command.upgrade(alembic_cfg, "head")

    async def cleanup(self) -> None:
        """Clean up test database."""
        try:
            admin_engine = create_async_engine(self.admin_url)

            async with admin_engine.connect() as conn:
                # Terminate existing connections
                await conn.execute(text("COMMIT"))
                await conn.execute(
                    text(
                        f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        f"WHERE datname = '{self.database_name}' AND pid != pg_backend_pid()"
                    )
                )

                # Drop database
                await conn.execute(text(f"DROP DATABASE IF EXISTS {self.database_name}"))

            await admin_engine.dispose()
        except Exception as e:
            print(
                f"Warning: Could not clean up test database {self.database_name}: {e}"
            )


async def reset_database_tables(engine: AsyncEngine) -> None:
    """Reset all tables in the database (for individual test cleanup)."""
    from src.app.core.db.base_model import Base

    async with engine.connect() as conn:
        # Drop all tables
        await conn.run_sync(Base.metadata.drop_all)
        # Recreate all tables
        await conn.run_sync(Base.metadata.create_all)
        await conn.commit()
