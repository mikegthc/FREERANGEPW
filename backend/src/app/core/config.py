"""Application configuration."""

import datetime
import os
import secrets
from decimal import Decimal
from pathlib import Path
from typing import Any

from loguru import logger
from pydantic import PostgresDsn, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings

# Read backend version from version.txt file and last modified timestamp
try:
    version_file_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "version.txt")
    logger.info(f"Reading version from {version_file_path}")
    with open(version_file_path) as f:
        VERSION = f.read().strip()
        BUILD = datetime.datetime.fromtimestamp(os.path.getmtime(version_file_path)).strftime("%Y-%m-%d")
except Exception as e:
    logger.error(f"Could not read version from {version_file_path}: {str(e)}")
    VERSION = "unknown"  # Default backend version if file reading fails
    BUILD = "unknown"  # Default build date if file reading fails


class Settings(BaseSettings):
    """Application settings."""

    # Application Info
    PROJECT_NAME: str = "AI Marketing Suite"
    VERSION: str = VERSION
    BUILD: str = BUILD
    DESCRIPTION: str = "AI-powered marketing suite for content optimization and SEO analysis"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "local"  # Updated to match .env default value

    # Worker settings
    WORKER_JOB_TIMEOUT: int = 600  # 10 minutes default
    WORKER_HEALTH_CHECK_INTERVAL: int = 30  # seconds
    WORKER_MAX_JOBS: int = 10
    WORKER_POLL_DELAY: float = 3.0
    WORKER_CLEANUP_INTERVAL: int = 60
    WORKER_JOB_RESULT_TTL: int = 600  # 10 minutes default
    WORKER_RELOAD: bool = False
    WORKER_MAX_RETRIES: int = 5  # Increased from 3 to 5
    WORKER_RETRY_DELAY: int = 10  # seconds
    WORKER_HTTP_TIMEOUT: float = 180.0  # Increased from 30.0 to 180.0 seconds
    WORKER_DB_TRANSACTION_TIMEOUT: float = 10.0  # seconds
    WORKER_MAX_KEYWORDS: int = 50  # Maximum number of keywords to extract
    WORKER_QUEUE_NAME: str = "arq:queue"

    # License Info
    LICENSE_NAME: str = "MIT"

    # Contact Info
    CONTACT_NAME: str = "Digital Loop"
    CONTACT_EMAIL: str = "info@digitalloop.ai"
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "admin"

    # BACKEND_CORS_ORIGINS is a comma-separated list of origins
    # e.g: "http://localhost,http://localhost:4200,http://localhost:3000"
    BACKEND_CORS_ORIGINS: list[str] = []

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: str | list[str]) -> list[str] | str:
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
    SQLALCHEMY_DATABASE_URI: str | None = None
    DB_ECHO_LOG: bool = False

    @field_validator("SQLALCHEMY_DATABASE_URI", mode="before")
    @classmethod
    def assemble_db_connection(cls, v: str | None, info: ValidationInfo) -> Any:
        """Assemble database connection URI."""
        if isinstance(v, str):
            return v

        values = info.data
        return PostgresDsn.build(
            scheme="postgresql+asyncpg",
            username=values.get("POSTGRES_USER"),
            password=values.get("POSTGRES_PASSWORD"),
            host=values.get("POSTGRES_SERVER", ""),
            port=values.get("POSTGRES_PORT", 5432),
            path=values.get("POSTGRES_DB", ""),  # Remove leading slash
        ).unicode_string()

    # JWT
    SECRET_KEY: str = secrets.token_urlsafe(32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Redis
    REDIS_QUEUE_HOST: str = "localhost"
    REDIS_QUEUE_PORT: int = 6379
    REDIS_QUEUE_USERNAME: str | None = None
    REDIS_QUEUE_PASSWORD: str | None = None
    REDIS_QUEUE_SSL_ENABLED: bool | None = False
    REDIS_DB: int = 0

    REDIS_CACHE_HOST: str = "localhost"
    REDIS_CACHE_PORT: int = 6379
    REDIS_CACHE_USERNAME: str | None = None
    REDIS_CACHE_PASSWORD: str | None = None
    REDIS_CACHE_SSL_ENABLED: bool | None = False

    @field_validator("REDIS_QUEUE_USERNAME", mode="before")
    @classmethod
    def validate_redis_queue_username(cls, v: str | None) -> str | None:
        """Validate Redis queue username, empty string becomes None."""
        if v == "":
            return None
        return v

    @field_validator("REDIS_QUEUE_PASSWORD", mode="before")
    @classmethod
    def validate_redis_queue_password(cls, v: str | None) -> str | None:
        """Validate Redis queue password, empty string becomes None."""
        if v == "":
            return None
        return v

    # OAuth Settings
    OAUTH_SERVER_METADATA_URL: str = ""
    OAUTH_AUTH_URL: str = ""
    OAUTH_REDIRECT_URI: str = "http://localhost:3000/api/auth/callback"
    OAUTH_TOKEN_URL: str = ""
    OAUTH_USER_INFO_URL: str = ""
    OAUTH_CLIENT_ID: str = ""
    OAUTH_CLIENT_SECRET: str = ""
    OAUTH_SCOPE: str = "openid az_role"
    OAUTH_SUCCESS_URL: str = "http://localhost:3000"

    # OAuth Permissions
    OAUTH_PERMISSION_FIELD: str = "az_entitlements"
    OAUTH_PERMISSION_PREFIX: str = "AICL_SEO_BRIEFING"
    OAUTH_PERMISSION_SUPERUSER: str = "SUPERADMIN"
    OAUTH_FALLBACK_DOMAIN: str = "ALLIANZ_DE"

    # Mocked OAuth permissions (comma separated list with OAUTH_PERMISSION_PREFIX + ROLE + "_" + DOMAIN)
    MOCK_OAUTH_PERMISSIONS: str = ""

    # Email Settings
    MAIL_USERNAME: str = ""
    MAIL_PASSWORD: SecretStr = SecretStr("")
    MAIL_FROM: str = ""
    MAIL_PORT: int = 587
    MAIL_SERVER: str = ""
    MAIL_FROM_NAME: str = ""
    MAIL_STARTTLS: bool = True
    MAIL_SSL_TLS: bool = False
    MAIL_USE_CREDENTIALS: bool = True
    MAIL_TEMPLATE_FOLDER: Path = Path(__file__).parents[3] / "templates" / "email"

    # OpenAI or Azure OpenAI API
    OPENAI_API_TYPE: str = "openai"  # "openai" (default) or "azure"

    # OpenAI Credentials (see https://platform.openai.com)
    OPENAI_API_URL: str = "https://api.openai.com/v1"
    OPENAI_API_KEY: str = ""  # OpenAI API key for GPT-4 access
    OPENAI_MODEL: str = "gpt-4o"  # Default model for OpenAI "gpt-4o" or Azure "gpt-4.1"
    OPENAI_MODEL_FOR_PLACEMENT: str = "o3"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"

    # Azure OpenAI Credentials (see https://portal.azure.com)
    AZURE_OPENAI_ENDPOINT: str = ""  # Azure OpenAI endpoint (required)
    AZURE_OPENAI_API_KEY: str = ""  # Azure OpenAI API key for GPT-4 access
    AZURE_OPENAI_API_VERSION: str = ""  # Azure OpenAI API version (required)

    # Langfuse Settings
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "http://localhost:3003"

    # AWS Bedrock Settings
    BEDROCK_ACCESS_KEY_ID: str = ""
    BEDROCK_SECRET_ACCESS_KEY: str = ""
    BEDROCK_REGION: str = "us-east-1"

    # External APIs
    SERPAPI_KEY: str = ""
    FIRECRAWL_API_KEY: str = ""
    SEMRUSH_API_KEY: str = ""
    GSC_CREDENTIALS: str = ""  # Google Search Console API credentials (base64 encoded)
    GOOGLE_ADS_JSON_KEY_BASE64: str = ""  # Google Ads API credentials (base64 encoded)
    GOOGLE_ADS_IMPERSONATED_EMAIL: str = ""  # Google Ads impersonated email
    GOOGLE_ADS_DEVELOPER_TOKEN: str = ""  # Google Ads Developer Token
    GOOGLE_ADS_LOGIN_CUSTOMER_ID: str = ""  # Google Ads Login Customer ID
    GOOGLE_ADS_CUSTOMER_ID: str = ""  # Google Ads Customer ID (base64 encoded)
    MOCK_API: bool = False  # Set to True to use mock data instead of real API calls
    SEMRUSH_API_URL: str = "https://api.semrush.com/"

    # Operation Costs
    COST_PER_BRIEF_CREATION: Decimal = Decimal("0.5")
    COST_PER_CONT_OPT_RW: Decimal = Decimal("0.03")
    COST_PER_CONT_OPT_RW_MULTI: Decimal = Decimal("0.04")
    COST_PER_CONT_OPT_RW_META: Decimal = Decimal("0.15")
    COST_PER_CONT_OPT_GEN: Decimal = Decimal("0.15")
    COST_PER_CONT_OPT_GEN_META: Decimal = Decimal("0.15")
    COST_PER_CONT_OPT_GEN_KW_REASONING: Decimal = Decimal("0.05")
    COST_PER_CONT_OPT_GEN_HEADLINES: Decimal = Decimal("0.15")

    # Files
    PROMPT_FILE: str = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "prompts.json")

    SEMRUSH_RELATED_KEYWORD_COUNT: int = 200
    SEMRUSH_QUESTIONS_COUNT: int = 20
    KEYWORD_SCORING_WEIGHTS: list[float] = [
        0.1,
        0.1,
        0.05,
        0.7,
        0.05,
    ]  # Weights for [intent, volume, gap, similarity, difficulty]
    SEMRUSH_DATA_BATCH_SIZE: int = 100

    DOMAIN_BLACKLIST: list[str] = [
        "check24",
        "idealo",
        "Preisvergleich",
        "Geizhals",
        "billiger.de",
        "guenstiger.de",
        "reddit",
    ]

    BRAND_NAMES: list[str] = [
        "AXA",
        "HUK",
        "Coburg",
        "HUK24",
        "Siemens",
        "R+V",
        "DEVK",
        "ERGO",
        "LVM",
        "VHV",
        "Zurich Versicherung",
        "ADAC",
        "Adler",
        "ADMIRAL",
        "Barmenia",
        "Bavaria Direkt",
        "Bayerische Beamten Versicherung",
        "Continental",
        "DA Direkt",
        "DBV",
        "DEBEKA",
        "Gothaer",
        "Helvetia",
        "Itzehoer",
        "Lippische",
        "Mecklenburgische",
        "Nürsberger",
        "Iduna",
        "Sparkasse",
        "Universia",
        "kfz24",
        "kfz 24",
        "check24",
        "tk",
        "verivox",
    ]

    # Add OpenAI-specific settings
    OPENAI_TIMEOUT: float = 180.0  # 3 minutes timeout for OpenAI requests
    CIRCUIT_BREAKER_TIMEOUT: float = 60.0  # 1 minute timeout for circuit breaker

    model_config = {
        "case_sensitive": True,
        "env_file": os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), ".env"),
        "extra": "allow",  # Allow extra fields from environment
    }


settings = Settings()
