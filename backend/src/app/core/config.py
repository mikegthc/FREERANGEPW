"""Application configuration."""
import os
from typing import Any, Dict, List, Optional, Union

from pydantic import AnyHttpUrl, PostgresDsn, validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""

    # Application Info
    APP_NAME: str = "AI Marketing Suite"
    APP_VERSION: str = "0.1.0"
    APP_DESCRIPTION: str = "AI-powered marketing suite for content optimization and SEO"
    API_V1_STR: str = "/api/v1"

    # License Info
    LICENSE_NAME: str = "MIT"

    # Contact Info
    CONTACT_NAME: str = "Digital Loop"
    CONTACT_EMAIL: str = "info@digitalloop.ai"
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "admin"

    # BACKEND_CORS_ORIGINS is a comma-separated list of origins
    # e.g: "http://localhost,http://localhost:4200,http://localhost:3000"
    BACKEND_CORS_ORIGINS: List[AnyHttpUrl] = []

    @validator("BACKEND_CORS_ORIGINS", pre=True)
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> Union[List[str], str]:
        """Assemble CORS origins."""
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError(v)

    # Database
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "ai_marketing_suite"
    SQLALCHEMY_DATABASE_URI: Optional[PostgresDsn] = None
    DB_ECHO_LOG: bool = False

    @validator("SQLALCHEMY_DATABASE_URI", pre=True)
    def assemble_db_connection(cls, v: Optional[str], values: Dict[str, Any]) -> Any:
        """Assemble database connection URI."""
        if isinstance(v, str):
            return v
        
        # Add port to the connection if specified
        port = values.get("POSTGRES_PORT")
        host = values.get("POSTGRES_SERVER")
        if port:
            host = f"{host}:{port}"
            
        url = PostgresDsn.build(
            scheme="postgresql+asyncpg",
            username=values.get("POSTGRES_USER"),
            password=values.get("POSTGRES_PASSWORD"),
            host=host,
            path=values.get("POSTGRES_DB") or "",  # Remove the leading slash
        )
        print(f"Database URL: {url}")
        return url

    # JWT
    SECRET_KEY: str = "your-secret-key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: Optional[str] = None

    class Config:
        """Pydantic config."""

        case_sensitive = True
        env_file = ".env"
        extra = "allow"  # Allow extra fields from environment


settings = Settings()
