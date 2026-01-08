import pytest
from loguru import logger
from unittest.mock import patch

from src.app.core.worker.tasks.keyword_extraction_tasks import (
    KeywordAIService,
    KeywordIntentRequest,
)


@pytest.mark.asyncio
async def test_get_keyword_intents(worker_ctx):
    """Test keyword intent extraction with mocked AI service."""
    # Force mock mode for this service
    with patch("src.app.core.worker.tasks.keyword_extraction_tasks.settings.MOCK_API", True):
        service = KeywordAIService(worker_ctx=worker_ctx)

        request = KeywordIntentRequest(
            keywords=["etf kosten beispiele", "etf sparplan rechner mit prognose"],
            language="de"
        )
        response = await service.get_keyword_intents(request)
        logger.info(response)

        # Mock should return one intent per keyword
        assert len(response.intents) == len(request.keywords)
        assert response.error is None or response.error == ""
