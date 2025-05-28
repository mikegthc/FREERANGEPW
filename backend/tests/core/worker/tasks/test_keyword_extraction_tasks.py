import pytest
from loguru import logger

from src.app.core.worker.tasks.keyword_extraction_tasks import (
    KeywordAIService,
    KeywordIntentRequest,
    KeywordIntentResponse,
)

keyword_ai_service = KeywordAIService()


@pytest.mark.asyncio
async def test_get_keyword_intents():
    request = KeywordIntentRequest(
        keywords=["etf kosten beispiele", "etf sparplan rechner mit prognose"], language="de"
    )
    response = await keyword_ai_service.get_keyword_intents(request)
    logger.info(response)
    assert len(response.intents) == len(request.keywords)
