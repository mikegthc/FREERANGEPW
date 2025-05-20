import pytest
from loguru import logger

from src.app.services.semrush_service import SemrushService, SemrushKeywordRequest,SemrushKeywordDataRequest

@pytest.fixture
async def semrush_service():
    return SemrushService(mock=False)

@pytest.mark.asyncio
async def test_get_related_questions(semrush_service):
    request = SemrushKeywordRequest(
        keyword="kfz-versicherung",
        database="de",
        keyword_count=2
    )
    response = await semrush_service.get_related_questions(request)
    assert response.data
    assert len(response.data) == 2

@pytest.mark.asyncio
async def test_get_related_keywords(semrush_service):
    request = SemrushKeywordRequest(
        keyword="kfz-versicherung",
        database="de",
        keyword_count=2
    )
    response = await semrush_service.get_related_keywords(request)
    assert response.data
    assert len(response.data) == 2
    
@pytest.mark.asyncio
async def test_get_keyword_data(semrush_service):
    request = SemrushKeywordDataRequest(
        keywords=["etf kosten beispiele", "etf sparplan rechner mit prognose"],
        database="de"
    )
    response = await semrush_service.get_keyword_data(request)
    assert response.data
    assert len(response.data) == 2