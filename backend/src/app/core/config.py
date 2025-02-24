"""Application configuration."""
import os
from typing import Any, Dict, List, Optional, Union

from pydantic import AnyHttpUrl, PostgresDsn, validator
from pydantic_settings import BaseSettings
import secrets


class Settings(BaseSettings):
    """Application settings."""

    # Application Info
    PROJECT_NAME: str = "AI Marketing Suite"
    VERSION: str = "0.1.0"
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
    BACKEND_CORS_ORIGINS: List[str] = []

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
    POSTGRES_PORT: int = 5432
    SQLALCHEMY_DATABASE_URI: Optional[str] = None
    DB_ECHO_LOG: bool = False

    @validator("SQLALCHEMY_DATABASE_URI", pre=True)
    def assemble_db_connection(cls, v: Optional[str], values: Dict[str, Any]) -> Any:
        """Assemble database connection URI."""
        if isinstance(v, str):
            return v

        return PostgresDsn.build(
            scheme="postgresql+asyncpg",
            username=values.get("POSTGRES_USER"),
            password=values.get("POSTGRES_PASSWORD"),
            host=values.get("POSTGRES_SERVER", ""),
            port=values.get("POSTGRES_PORT", 5432),
            path=values.get('POSTGRES_DB', ''),  # Remove leading slash
        ).unicode_string()

    # JWT
    SECRET_KEY: str = secrets.token_urlsafe(32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Redis
    REDIS_QUEUE_HOST: str = "localhost"
    REDIS_QUEUE_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: Optional[str] = None

    @validator("REDIS_PASSWORD", pre=True)
    def validate_redis_password(cls, v: Optional[str]) -> Optional[str]:
        """Validate Redis password, empty string becomes None."""
        if v == "":
            return None
        return v

    # External APIs
    SERPAPI_KEY: str = ""
    FIRECRAWL_API_KEY: str = ""
    OPENAI_API_KEY: str = ""  # OpenAI API key for GPT-4 access
    OPENAI_MODEL: str = "gpt-4o-mini"  # Default model to use
    MOCK_API: bool = False  # Set to True to use mock data instead of real API calls

    class Config:
        """Pydantic config."""

        case_sensitive = True
        env_file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), ".env")
        extra = "allow"  # Allow extra fields from environment


settings = Settings()
