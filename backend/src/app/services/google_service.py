import base64
import json
import os
import typing
from collections.abc import MutableMapping
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build
from loguru import logger

if typing.TYPE_CHECKING:
    from googleapiclient._apis.searchconsole.v1 import SearchConsoleResource  # type: ignore[import]

from src.app.core.utils.circuit_breaker import CircuitBreaker


class GoogleService:
    """Service for interacting with Google APIs."""

    def __init__(self, worker_ctx: MutableMapping[str, Any] | None = None):
        """Initialize Google service with circuit breaker.

        Args:
            worker_ctx: Optional worker context
        """
        # Get or create circuit breaker
        self.circuit_breaker: CircuitBreaker | None = None
        if worker_ctx and "gsc_circuit" in worker_ctx:
            self.circuit_breaker = worker_ctx["gsc_circuit"]
        else:
            self.circuit_breaker = CircuitBreaker(
                name="gsc-api",
                failure_threshold=3,
                recovery_timeout=120,
                timeout=90.0,  # Lower the timeout from 60s to 45s to fail faster
            )
            if worker_ctx:
                worker_ctx["gsc_circuit"] = self.circuit_breaker

        logger.debug("GoogleService initialized with circuit breaker")

    async def get_search_console_service(self) -> "SearchConsoleResource | None":
        """Initialize and return a Google Search Console service.

        Args:
            secret: Base64-encoded JSON credentials for Google Search Console

        Returns:
            A Google Search Console service object or None if initialization fails
        """
        # Try to get credentials from settings first
        try:
            from src.app.core.config import settings

            secret: str | None = settings.GSC_CREDENTIALS
        except ImportError:
            logger.warning("Could not import settings, falling back to environment variables")

        # Then fall back to environment variable
        if not secret:
            secret = os.getenv("GSC_CREDENTIALS")

        if not secret:
            logger.warning("GSC_CREDENTIALS not found in settings or environment variables")
            return None

        decoded_creds: str | None = None
        cred_dict: dict[str, Any] | None = None

        # Define function that will be protected by circuit breaker
        async def initialize_gsc_service() -> "SearchConsoleResource":
            nonlocal decoded_creds, cred_dict
            # Decode and parse the credentials
            decoded_creds = base64.b64decode(secret).decode("utf-8")
            cred_dict = json.loads(decoded_creds)

            # Create credentials object directly from the dictionary
            credentials = service_account.Credentials.from_service_account_info(
                cred_dict,
                scopes=[
                    "https://www.googleapis.com/auth/webmasters",
                    "https://www.googleapis.com/auth/webmasters.readonly",
                ],
            ).with_subject("om@digital-loop.com")

            service: "SearchConsoleResource" = build(
                "searchconsole", "v1", credentials=credentials, cache_discovery=False
            )

            return service

        try:
            # Use circuit breaker to protect initialization
            if self.circuit_breaker:
                return await self.circuit_breaker.execute(initialize_gsc_service)
            else:
                return await initialize_gsc_service()
        except json.JSONDecodeError as e:
            logger.error(f"GSC credentials JSON decoding error: {e}")
            if decoded_creds:
                logger.error(f"First 20 characters of decoded credentials: {decoded_creds[:20]}...")
            return None
        except ValueError as e:
            logger.error(f"GSC credentials value error: {e}")
            if cred_dict:
                logger.error(
                    f"Credential details - Type: {cred_dict.get('type', 'MISSING')}, Project ID: {cred_dict.get('project_id', 'MISSING')}"
                )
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
