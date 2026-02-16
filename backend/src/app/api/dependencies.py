"""API dependencies."""

from collections.abc import AsyncGenerator
from typing import Annotated, cast

from arq.connections import ArqRedis, RedisSettings
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from fastapi_limiter import default_identifier
from fastapi_mail import ConnectionConfig, FastMail
from jose import jwt
from jose.exceptions import JWTError
from loguru import logger
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.core.db.database import get_db
from src.app.core.exceptions.http_exceptions import ForbiddenException
from src.app.core.redis_pool import get_arq_redis
from src.app.core.security import ALGORITHM, SECRET_KEY, TokenType, verify_token
from src.app.crud import crud_tenant_users, crud_users
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User
from src.app.schemas.token import TokenPayload
from src.app.services.ai_service import AIService
from src.app.services.content_optimization_service import ContentRewriteService
from src.app.services.rag_service import RAGService

reusable_oauth2 = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login/access-token")


async def get_current_user(db: AsyncSession = Depends(get_db), token: str = Depends(reusable_oauth2)) -> User:
    """Get the current user based on the JWT token."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        token_data = TokenPayload(**payload)
    except (JWTError, ValidationError) as e:
        logger.error(f"Error decoding token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )

    user = await crud_users.get(db, id=token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


async def get_current_active_user(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    """Get the current active user."""
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


async def get_current_active_superuser(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    """Get the current active superuser."""
    if not current_user.is_superuser:
        raise HTTPException(status_code=400, detail="The user doesn't have enough privileges")
    return current_user


async def get_current_tenant_user(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user), tenant_id: int | None = None
) -> TenantUser:
    """Get the current tenant user."""
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Tenant ID is required")

    tenant_user = await crud_tenant_users.get_tenant_user(db, user_id=current_user.id, tenant_id=tenant_id)
    if not tenant_user:
        raise ForbiddenException("User does not have access to this tenant")

    return tenant_user


async def get_arq_redis_pool() -> AsyncGenerator[ArqRedis]:
    """Get a Redis connection from the pool for ARQ.

    This is a dependency that can be used in FastAPI endpoints.
    """
    redis_settings = RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        username=settings.REDIS_QUEUE_USERNAME
        if hasattr(settings, "REDIS_QUEUE_USERNAME") and settings.REDIS_QUEUE_USERNAME
        else None,
        password=settings.REDIS_QUEUE_PASSWORD
        if hasattr(settings, "REDIS_QUEUE_PASSWORD") and settings.REDIS_QUEUE_PASSWORD
        else None,
        ssl=settings.REDIS_QUEUE_SSL_ENABLED
        if hasattr(settings, "REDIS_QUEUE_SSL_ENABLED") and settings.REDIS_QUEUE_SSL_ENABLED
        else False,
        database=settings.REDIS_DB,
    )

    redis = await get_arq_redis(redis_settings)
    try:
        yield redis
    finally:
        await redis.close()


async def get_ai_service() -> AIService:
    """Get the AI service client."""

    if not hasattr(settings, "OPENAI_API_KEY") or not settings.OPENAI_API_KEY:
        raise HTTPException(status_code=500, detail="OpenAI API key is not configured")

    return AIService(api_key=settings.OPENAI_API_KEY)


async def get_content_rewrite_service(
    ai_service: AIService = Depends(get_ai_service),
) -> ContentRewriteService:
    """Get the content rewrite service."""
    return ContentRewriteService(ai_service=ai_service)


async def get_fast_mail() -> FastMail:
    """Get FastMail instance."""
    mail_config = ConnectionConfig(
        MAIL_USERNAME=settings.MAIL_USERNAME,
        MAIL_PASSWORD=settings.MAIL_PASSWORD,
        MAIL_FROM=settings.MAIL_FROM,
        MAIL_PORT=settings.MAIL_PORT,
        MAIL_SERVER=settings.MAIL_SERVER,
        MAIL_FROM_NAME=settings.MAIL_FROM_NAME,
        MAIL_STARTTLS=settings.MAIL_STARTTLS,
        MAIL_SSL_TLS=settings.MAIL_SSL_TLS,
        USE_CREDENTIALS=settings.MAIL_USE_CREDENTIALS,
        VALIDATE_CERTS=True,
        TEMPLATE_FOLDER=settings.MAIL_TEMPLATE_FOLDER,
    )
    return FastMail(mail_config)


async def get_rag_service() -> RAGService:
    """Get the RAG service client."""
    if (
        not hasattr(settings, "BEDROCK_SECRET_ACCESS_KEY")
        or not settings.BEDROCK_SECRET_ACCESS_KEY
    ):
        raise HTTPException(status_code=500, detail="Bedrock API key is not configured")
    return RAGService()


async def get_optional_user(request: Request, db: AsyncSession = Depends(get_db)) -> User | None:
    """Get current user from token if available."""
    try:
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not token:
            return None

        token_data = await verify_token(token, TokenType.ACCESS, db)
        if not token_data:
            return None

        user = await crud_users.get(db=db, id=int(token_data.user_id))
        if not user or not user.is_active:
            return None

        return user
    except Exception:
        return None


async def get_default_tenant(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> Tenant | None:
    """Get the default tenant for the current user."""
    if current_user.is_superuser:
        return None
    # Get tenant_user relationship
    stmt_tu = select(TenantUser).where(TenantUser.user_id == current_user.id, TenantUser.is_deleted == False).limit(1)
    result_tu = await db.execute(stmt_tu)
    tenant_user = result_tu.scalar_one_or_none()

    if not tenant_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User is not associated with any tenant")

    # Get tenant
    stmt = select(Tenant).where(Tenant.id == tenant_user.tenant_id)
    result = await db.execute(stmt)
    tenant = result.scalar_one_or_none()

    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")

    return tenant


async def ratelimit_identifier(
    request: Request,
) -> str:
    try:
        if (token := await reusable_oauth2(request)) is None:
            raise HTTPException(
                status_code=401, detail="Invalid authentication credentials"
            )
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        token_data = TokenPayload(**payload)

        return f"user:{token_data.sub}"
    except (JWTError, ValidationError, HTTPException):
        return cast(str, await default_identifier(request))
