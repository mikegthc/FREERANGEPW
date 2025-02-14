"""Script to test complete authentication flow."""
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict

import httpx

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_URL = "http://localhost:8000/api/v1"


async def test_auth_flow() -> None:
    """Test the complete authentication flow."""
    async with httpx.AsyncClient(base_url=BASE_URL, follow_redirects=True) as client:
        try:
            # Step 1: Login
            logger.info("Testing login...")
            login_data = {
                "email": settings.ADMIN_EMAIL,
                "password": settings.ADMIN_PASSWORD
            }
            response = await client.post("/login/", json=login_data)
            
            if response.status_code != 200:
                logger.error(f"Login failed with status {response.status_code}")
                logger.error(f"Response: {response.text}")
                return
                
            token_data = response.json()
            logger.info("✅ Login successful!")
            logger.info(f"User details: {json.dumps(token_data['user'], indent=2)}")
            
            # Save access token and refresh token cookie for next requests
            access_token = token_data["access_token"]
            headers = {"Authorization": f"Bearer {access_token}"}
            refresh_token = response.cookies.get("refresh_token")
            
            if not refresh_token:
                logger.error("No refresh token found in login response cookies")
                logger.error(f"Available cookies: {response.cookies}")
                return
            
            # Step 2: Try accessing a protected endpoint
            logger.info("\nTesting protected endpoint access...")
            response = await client.get("/users/me", headers=headers)
            
            if response.status_code != 200:
                logger.error(f"Protected endpoint access failed with status {response.status_code}")
                logger.error(f"Response: {response.text}")
                return
                
            user_data = response.json()
            logger.info("✅ Protected endpoint access successful!")
            logger.info(f"Current user: {json.dumps(user_data, indent=2)}")
            
            # Step 3: Test token refresh
            logger.info("\nTesting token refresh...")
            response = await client.post("/login/refresh-token", cookies={"refresh_token": refresh_token})
            
            if response.status_code != 200:
                logger.error(f"Token refresh failed with status {response.status_code}")
                logger.error(f"Response: {response.text}")
                return
                
            new_token_data = response.json()
            logger.info("✅ Token refresh successful!")
            logger.info(f"New token expiry: {new_token_data['expires_in']} seconds")
            
            # Step 4: Logout
            logger.info("\nTesting logout...")
            response = await client.post("/logout/", headers=headers)
            
            if response.status_code != 200:
                logger.error(f"Logout failed with status {response.status_code}")
                logger.error(f"Response: {response.text}")
                return
                
            logger.info("✅ Logout successful!")
            
            # Step 5: Verify token is invalidated
            logger.info("\nVerifying token invalidation...")
            response = await client.get("/users/me", headers=headers)
            
            if response.status_code == 401:
                logger.info("✅ Token properly invalidated!")
            else:
                logger.error(f"Token still valid! Status: {response.status_code}")
                logger.error(f"Response: {response.text}")
            
        except Exception as e:
            logger.error(f"Error during auth flow test: {str(e)}")
            raise


def main() -> None:
    """Run script."""
    try:
        asyncio.run(test_auth_flow())
    except Exception as e:
        logger.error(f"Error: {e}")
        raise


if __name__ == "__main__":
    main() 