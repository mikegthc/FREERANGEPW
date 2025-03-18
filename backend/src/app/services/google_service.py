import os
import json
import base64
from loguru import logger

from google.oauth2 import service_account
from googleapiclient.discovery import build

class GoogleService:
    """Service for interacting with Google APIs."""

    def __init__(self):
        pass

    async def get_search_console_service(self):
        """
        Initialize and return a Google Search Console service.
        
        Args:
            secret: Base64-encoded JSON credentials for Google Search Console
            
        Returns:
            A Google Search Console service object or None if initialization fails
        """
        # Then try to get credentials from settings
        try:
            from src.app.core.config import settings
            secret = settings.GSC_CREDENTIALS
        except ImportError:
            logger.warning("Could not import settings, falling back to environment variables")
        
        # Finally, fall back to environment variable
        if not secret:
            secret = os.getenv('GSC_CREDENTIALS')
            
        if not secret:
            logger.warning("GSC_CREDENTIALS not found in settings or environment variables")
            return None

        try:
            # Decode and parse the credentials
            decoded_creds = base64.b64decode(secret).decode("utf-8")
            cred_dict = json.loads(decoded_creds)
            
            # Create credentials object directly from the dictionary
            credentials = service_account.Credentials.from_service_account_info(
                cred_dict,
                scopes=['https://www.googleapis.com/auth/webmasters', 'https://www.googleapis.com/auth/webmasters.readonly']
            ).with_subject("om@digital-loop.com")

            service = build('searchconsole', 'v1',
                          credentials=credentials, cache_discovery=False)
            
            return service
            
        except json.JSONDecodeError as e:
            logger.error(f"GSC credentials JSON decoding error: {e}")
            logger.error(f"First 20 characters of decoded credentials: {decoded_creds[:20]}...")
            return None
        except ValueError as e:
            logger.error(f"GSC credentials value error: {e}")
            logger.error(f"Credential details - Type: {cred_dict.get('type', 'MISSING')}, Project ID: {cred_dict.get('project_id', 'MISSING')}")
            return None
        except TypeError as e:
            logger.error(f"GSC credentials type error: {e}")
            logger.error(f"Credential details type: {type(cred_dict)}")
            return None
        except Exception as e:
            logger.error(f"GSC service initialization error: {type(e).__name__}: {str(e)}")
            import traceback
            logger.error(f"GSC error traceback: {traceback.format_exc()}")
            return None 