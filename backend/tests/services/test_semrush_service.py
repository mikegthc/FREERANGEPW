import pytest
import httpx

from src.app.services.semrush_service import SemrushService, SemrushKeywordRequest, SemrushKeywordDataRequest, SemrushKeywordResponse
from src.app.core.config import settings

@pytest.fixture(scope="module")
def semrush_service() -> SemrushService:
    return SemrushService()


@pytest.mark.asyncio(scope="session")
async def test_get_related_keywords(semrush_service: SemrushService) -> None:
    request = SemrushKeywordRequest(keyword="kfz", database="de")
    results = await semrush_service.get_related_keywords(request)
    print(results)
    assert results.data

@pytest.mark.asyncio(scope="session")
async def test_get_keyword_data(semrush_service: SemrushService) -> None:
    request = SemrushKeywordDataRequest(keywords=["kfz", "versicherung"], database="de")
    results = await semrush_service.get_keyword_data(request)
    print(results)
    assert results.data
