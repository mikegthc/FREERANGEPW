import pytest
import httpx

from src.app.services.semrush_service import SemrushService, SemrushKeywordRequest, SemrushKeywordDataRequest, SemrushKeywordResponse
from src.app.core.config import settings

@pytest.fixture(scope="module")
def semrush_service() -> SemrushService:
    return SemrushService()


@pytest.mark.asyncio(loop_scope="session")
async def test_get_related_keywords(semrush_service: SemrushService) -> None:
    request = SemrushKeywordRequest(keyword="kfz", database="de")
    results = await semrush_service.get_related_keywords(request)
    print(results)
    assert results.data

@pytest.mark.asyncio(loop_scope="session")
async def test_get_keyword_data(semrush_service: SemrushService) -> None:
    request = SemrushKeywordDataRequest(
        keywords=[
            "insuring your 4wd",
            "4x4 insurance",
            "ctp insurance",
            "insurance for 4wd",
            "4×4 insurance",
            "comprehensive car insurance",
            "off-road driving insurance",
            "4wd modifications coverage",
            "off-road recovery costs",
            "vehicle breakdown recovery",
            "insurance for four-wheel drive",
            "ctp insurance for 4wd",
            "specialist 4×4 insurance",
            "insurance policy inclusions",
            "insurance policy exclusions",
            "optional cover for 4wd",
            "insurance premiums for 4×4",
            "cost of 4wd insurance",
            "4wd insurance for young drivers",
            "insurance for camper trailers",
            "towing coverage for 4wd"
        ],
        database="au"
    )
    results = await semrush_service.get_keyword_data(request)
    print(results)
    assert results.data

@pytest.mark.asyncio(loop_scope="session")
async def test_get_keyword_data_empty_keywords(semrush_service: SemrushService) -> None:
    request = SemrushKeywordDataRequest(
        keywords=[],
        database="au"
    )
    results = await semrush_service.get_keyword_data(request)
    assert not results.data
    assert results.error