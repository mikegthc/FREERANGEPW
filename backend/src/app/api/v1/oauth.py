import secrets
import urllib.parse
from datetime import timedelta
from typing import cast
from urllib.parse import quote_plus

from authlib.integrations.starlette_client import OAuth, OAuthError, StarletteOAuth2App
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db.database import get_db
from ...core.security import create_access_token, create_refresh_token
from ...crud import crud_tenant_users, crud_tenants, crud_users
from ...models.enums import UserRole
from ...models.user import User
from ...schemas.user import UserBase

# Initialize router
router = APIRouter()

# Initialize OAuth client
oauth = OAuth()

# Configure Allianz OAuth client
allianz: StarletteOAuth2App = oauth.register(
    name="allianz",
    server_metadata_url=settings.OAUTH_SERVER_METADATA_URL,
    client_id=settings.OAUTH_CLIENT_ID,
    client_secret=settings.OAUTH_CLIENT_SECRET,
    # authorize_url=settings.OAUTH_AUTH_URL, # not required if metadata_url is set
    # token_url=settings.OAUTH_TOKEN_URL, # not required if metadata_url is set
    client_kwargs={"scope": settings.OAUTH_SCOPE},
)


@router.get("/allianz")
async def login_allianz(request: Request) -> RedirectResponse:
    """Initiate Allianz OAuth login flow."""
    redirect_uri = settings.OAUTH_REDIRECT_URI
    logger.info(f"Session before OAuth redirect: {request.session}")

    # Generate a secure random state parameter
    state = secrets.token_urlsafe(16)
    request.session["oauth_state"] = state
    logger.info(f"Generated OAuth state: {state}")

    try:
        # Initiate OAuth flow with Allianz, pass the redirect_uri as a named parameter
        logger.info(f"Redirecting to Allianz OAuth with callback URL: {redirect_uri}")
        response: RedirectResponse = await allianz.authorize_redirect(
            request,
            redirect_uri=redirect_uri,
            state=state,  # Explicitly pass the state parameter
        )
        return response
    except OAuthError as e:
        logger.error(f"Error occurred during OAuth authorization: {e.error}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error occurred during OAuth authorization"
        ) from e


@router.get("/callback")
async def auth_callback(
    request: Request, response: RedirectResponse, db: AsyncSession = Depends(get_db)
) -> RedirectResponse:
    """Process OAuth callback from provider."""
    logger.info(f"Received OAuth callback request: {request.query_params}")
    logger.info(f"Session in callback: {request.session}")

    # Check if state matches
    expected_state = request.session.get("oauth_state")
    received_state = request.query_params.get("state")
    received_code = request.query_params.get("code")
    logger.info(f"Expected state: {expected_state}, Received state: {received_state} and code: {received_code}")

    try:
        logger.info(f"Requesting OAuth token from {settings.OAUTH_TOKEN_URL}...")
        token = await allianz.authorize_access_token(request)
        logger.info(f"Received OAuth token: {token}")

        # Get user info using the token
        token_response = await allianz.parse_id_token(token, nonce="")  # none is required here - why ever
        sub = cast(str | None, token_response.get("sub"))  # subscriber identifier
        logger.info(f"Subscriber identifier (sub): {sub}")

        if not sub:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Authentication Error: Subject identifier (sub) not provided by OAuth provider",
            )

        # Get userinfo from OAuth provider
        userinfo_response = await allianz.get(settings.OAUTH_USER_INFO_URL, token=token)
        userinfo = userinfo_response.json()
        logger.info(f"User info from OAuth provider: {userinfo}")

        # Get or create user in database
        user_exists = await crud_users.get_by_oauth_sub(db, oauth_sub=sub)
        logger.info(f"User in database: {user_exists.id if user_exists else 'None'}")

        if not user_exists:
            # Create a new user with data from OAuth
            new_user = await crud_users.create_oauth_user(
                db,
                obj_in={
                    "name": userinfo.get("name"),  # ToDo: check if this is available
                    "email": userinfo.get("email"),
                    "first_name": userinfo.get("given_name"),  # ToDo: check if this is available
                    "last_name": userinfo.get("family_name"),  # ToDo: check if this is available
                    "oauth_sub": sub,
                    "role": UserRole.VIEWER,  # default, not used anyway(?)
                },
            )
            logger.info(
                f"Created user in database: {new_user.id}, {new_user.email}, {new_user.name}, {new_user.first_name}, {new_user.last_name}"
            )

        user = await crud_users.get_by_oauth_sub(db, oauth_sub=sub)  # get final user data
        if user is None:
            raise OAuthError(
                error="user_not_found",
                description="User not found in database after OAuth authentication",
            )
        logger.info(f"Successfully authenticated user {user.id} with email {user.email}")

        # Mock viewer permissions
        if settings.MOCK_OAUTH_PERMISSIONS and settings.MOCK_OAUTH_PERMISSIONS != "":
            logger.info(f"Mocking OAuth permissions for user {user.id}: {settings.MOCK_OAUTH_PERMISSIONS}")
            await sync_user_permissions(db, user, settings.MOCK_OAUTH_PERMISSIONS.replace(" ", "").split(","))
        else:
            # Sync all permissions (domain, role) from userinfo
            await sync_user_permissions(db, user, userinfo.get(settings.OAUTH_PERMISSION_FIELD, []))

        # Generate tokens
        access_token = create_access_token(
            user.id, expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        )
        refresh_token = create_refresh_token(user.id, expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))

        # Redirect to frontend after successful authentication and set required cookies
        response = RedirectResponse(url=settings.OAUTH_SUCCESS_URL or "/")

        # Set refresh token in HTTP-only cookie
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
            path="/",
        )

        # Set auth token cookie for frontend
        response.set_cookie(
            key="auth_token",
            value=access_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            path="/",
        )

        # Create user info for response
        user_response = UserBase(
            email=user.email,
            username=user.username,
            name=user.name,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
        )

        # Set user cookie
        response.set_cookie(
            key="auth_user",
            value=urllib.parse.quote(user_response.model_dump_json()),
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            path="/",
        )

        # Redirect to frontend after successful authentication
        logger.info("Redirecting to main page for authenticated user: " + user_response.model_dump_json())
        return response

    except OAuthError as error:
        logger.error(f"OAuth error: {error}")
        return RedirectResponse(url=f"/login?error={quote_plus(error.error)}")
    except Exception as e:
        logger.error(f"Authentication failed: {str(e)}")
        return RedirectResponse(url=f"/login?error={quote_plus('Authentication failed')}")


# Sync user permissions from OAuth provider with database (format: "domain:role" e.g. "allianz.de:viewer", default role: viewer)
async def sync_user_permissions(db: AsyncSession, user: User, permissions: list[str]) -> None:
    tenant_ids = []

    try:
        # Normalize permissions to a list of strings
        if not permissions:
            permissions = []
        elif isinstance(permissions, str):
            permissions = [permissions]
        elif not isinstance(permissions, list):
            raise TypeError("Permissions must be a list of strings or a string.")

        # Add or update user roles for domains
        for permission in permissions:
            # Skip permission that do not start with the specified prefix
            if not permission.startswith(settings.OAUTH_PERMISSION_PREFIX):
                logger.warning(
                    f"Skipping permission '{permission}' as it does not start with the required prefix '{settings.OAUTH_PERMISSION_PREFIX}'"
                )
                continue

            # Remove the prefix and separator "_" from the permission
            permission = permission.replace(settings.OAUTH_PERMISSION_PREFIX + "_", "")

            if "_" not in permission:
                logger.warning(
                    f"Permission does not contain domain information: '{permission}', adding fallback domain info '{settings.OAUTH_FALLBACK_DOMAIN}'"
                )
                permission += "_" + settings.OAUTH_FALLBACK_DOMAIN

            # Split the permission into role and domain by first underscore
            role, domain = permission.lower().split("_", 1)
            if not domain:
                logger.warning(f"Permission '{permission}' does not contain a valid domain, skipping.")
                continue
            # Reconstruct the domain name
            domain = domain.replace("_", ".")
            logger.info(f"Found permission with role '{role}' and domain '{domain}' for user {user.id}")

            tenant = await crud_tenants.get_by_domain(db, domain=domain)
            if not tenant:
                logger.warning(f"Tenant with domain '{domain}' not found")
                continue
            tenant_ids.append(tenant.id)

            existing_tenant_user = await crud_tenant_users.get_tenant_user(db, user_id=user.id, tenant_id=tenant.id)
            logger.info(f"Checking for existing tenant-user association for user {user.id} and tenant {tenant.id}")
            if not existing_tenant_user:
                # Assign new role for tenant to user
                await crud_tenant_users.create_tenant_user(
                    db,
                    obj_in={
                        "user_id": user.id,
                        "tenant_id": tenant.id,
                        "role": role,
                        "is_deleted": False,
                    },
                )
                logger.info(f"Added permission for user {user.id} with role '{role}' for domain '{domain}'")
            else:
                # Update role for existing tenant-user association
                await crud_tenant_users.update_tenant_user(
                    db, user_id=user.id, tenant_id=tenant.id, role=role, is_deleted=False
                )
                logger.info(
                    f"Updated permission for user {user.id} and tenant {tenant.id} with role '{role}' for domain '{domain}'"
                )

        # Update superuser role and set users.is_superuser and users.role
        is_superuser = settings.OAUTH_PERMISSION_PREFIX + "_" + settings.OAUTH_PERMISSION_SUPERUSER in permissions
        if is_superuser:
            await crud_users.update(db, db_obj=user, obj_in={"is_superuser": True, "role": UserRole.ADMIN})
            logger.info(f"Updated user {user.id} with is_superuser=True and role ADMIN")
        else:
            await crud_users.update(db, db_obj=user, obj_in={"is_superuser": False, "role": UserRole.VIEWER})
            logger.info(f"Updated user {user.id} with is_superuser=False and role VIEWER")

        # Disable role for tenants not in permissions
        tenant_users = await crud_tenant_users.get_tenants_by_user(db, user_id=user.id)
        logger.info(f"Found {len(tenant_users)} tenant-user associations for user {user.id}")
        for tenant_user in tenant_users:
            logger.info(f"Checking tenant-user association for user {user.id} and tenant {tenant_user.tenant_id}")
            if tenant_user.tenant_id not in tenant_ids:
                # Disable user for this tenant
                await crud_tenant_users.update_tenant_user(
                    db, user_id=user.id, tenant_id=tenant_user.tenant_id, role=tenant_user.role, is_deleted=True
                )
                logger.info(
                    f"Removed permission for user {user.id} and tenant {tenant_user.tenant_id} for role '{tenant_user.role}'"
                )
        if not is_superuser and not tenant_ids:
            raise OAuthError(
                error="no_permissions",
                description="User has no permissions assigned in OAuth provider",
            )
    except Exception as e:
        logger.error(f"Error occurred during sync_user_permissions: {str(e)}")
        raise
