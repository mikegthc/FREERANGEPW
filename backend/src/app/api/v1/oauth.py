from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from authlib.integrations.starlette_client import OAuth, OAuthError
from datetime import timedelta
from src.app.core.config import settings
from src.app.core.db.database import get_db
from ...core.security import create_access_token, create_refresh_token
from ...schemas.user import UserBase
from loguru import logger
import secrets
from ...crud import crud_users
from ...crud import crud_tenants
from ...crud import crud_tenant_users
from ...models.enums import UserRole
import urllib.parse
from jose import JWTError, jwt

# Initialize router
router = APIRouter()

# Initialize OAuth client
oauth = OAuth()

# Configure Allianz OAuth client
allianz = oauth.register(
    name="allianz",
    server_metadata_url=settings.OAUTH_SERVER_METADATA_URL,
    client_id=settings.OAUTH_CLIENT_ID,
    client_secret=settings.OAUTH_CLIENT_SECRET,
    #authorize_url=settings.OAUTH_AUTH_URL, # not required if metadata_url is set
    #token_url=settings.OAUTH_TOKEN_URL, # not required if metadata_url is set
    client_kwargs={
        "scope": settings.OAUTH_SCOPE
    }
)

@router.get("/allianz")
async def login_allianz(request: Request):
    """Initiate Allianz OAuth login flow"""
    redirect_uri = settings.OAUTH_REDIRECT_URI
    logger.info(f"Session before OAuth redirect: {request.session}")
    
    # Generate a secure random state parameter
    state = secrets.token_urlsafe(16)
    request.session['oauth_state'] = state
    logger.info(f"Generated OAuth state: {state}")
    
    try:
        # Initiate OAuth flow with Allianz, pass the redirect_uri as a named parameter
        logger.info(f"Redirecting to Allianz OAuth with callback URL: {redirect_uri}")
        return await allianz.authorize_redirect(
            request, 
            redirect_uri=redirect_uri,
            state=state  # Explicitly pass the state parameter
        )
    except OAuthError as e:
        logger.error(f"Error occurred during OAuth authorization: {e.error}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error occurred during OAuth authorization") from e

@router.get("/callback")
async def auth_callback(
    request: Request, 
    response: RedirectResponse,
    db: AsyncSession = Depends(get_db)
):
    """Process OAuth callback from provider"""
    logger.info(f"Received OAuth callback request: {request.query_params}")
    logger.info(f"Session in callback: {request.session}")
    
    # Check if state matches
    expected_state = request.session.get('oauth_state')
    received_state = request.query_params.get('state')
    received_code = request.query_params.get('code')
    logger.info(f"Expected state: {expected_state}, Received state: {received_state} and code: {received_code}")
    
    try:
        logger.info(f"Requesting OAuth token from {settings.OAUTH_TOKEN_URL}...")
        token = await allianz.authorize_access_token(request)
        logger.info(f"Received OAuth token: {token}")
        
        # Get user info from token
        user_info = await allianz.parse_id_token(token, nonce="") # none is required here - why ever
        sub = user_info.get("sub") # subscriber identifier
        logger.info(f"Subscriber identifier (sub): {sub}")
        
        if not sub:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Subject identifier (sub) not provided by OAuth provider"
            )

        # Get or create user in database
        existing_user = await crud_users.get_by_oauth_sub(db, oauth_sub=sub)
        logger.info(f"Found user in database: {existing_user.id if existing_user else 'None'}")


        if not existing_user:
            # Create a new user with data from OAuth
            new_user = await crud_users.create_oauth_user(db, obj_in={
                "oauth_sub": sub,
                "role": UserRole.VIEWER
            })
            logger.info(f"Created new oauth user: {new_user}")

        user = await crud_users.get_by_oauth_sub(db, oauth_sub=sub)
        logger.info(f"Successfully authenticated user: {user.id}")

        # ToDo: Support multiple tenants depending on provided scopes (additional scope column in tenants table required)
        tenant = await crud_tenants.get_by_domain(db, domain="allianz.de")

        existing_tenant_user = await crud_tenant_users.get_tenant_user(db, user_id=user.id, tenant_id=tenant.id)
        if not existing_tenant_user:
            # Assign user to German tenant by default         
            await crud_tenant_users.create_tenant_user(db, obj_in={
                "user_id": user.id,
                "tenant_id": tenant.id,
                "role": UserRole.VIEWER # ToDo: support multiple tenants depending on provided scopes
            })
            logger.info(f"Assigned new oauth user {user.id} with to tenant: {tenant.id}")
        
        # Generate tokens      
        access_token = create_access_token(user.id, expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
        refresh_token = create_refresh_token(user.id, expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))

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
            secure=True,
            samesite="Strict",
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            path="/",
        )
        
        # Create user info for response
        user_response = UserBase(
            id=user.id,
            email=user.email,
            username=user.username,
            name=user.name,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
            role=user.role,
        )
        

        logger.info("Userinfo as JSON: " + user_response.model_dump_json())

        # Set user cookie
        response.set_cookie(
            key="app_user",
            value=urllib.parse.quote(user_response.model_dump_json()),
            secure=True,
            samesite="Strict",
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            path="/",
        )
        
        # Redirect to frontend after successful authentication
        return response

    except OAuthError as error:
        logger.error(f"OAuth error: {error}")
        return RedirectResponse(url=f"/login?error={error.error}")
    except Exception as e:
        logger.error(f"Authentication failed on line {e.__traceback__.tb_lineno}: {str(e)}")
        return RedirectResponse(url=f"/login?error=Authentication failed: {str(e)}")