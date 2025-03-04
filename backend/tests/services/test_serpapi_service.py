import pytest

from src.app.services.serp_service import SerpService, SerpApiKeywordRequest, SerpApiRequest, SerpApiResponse, SerpApiKeywordResponse


@pytest.fixture(scope="module")
def serp_service() -> SerpService:
    return SerpService()


@pytest.mark.asyncio(scope="session")
async def test_search(serp_service: SerpService) -> None:
    request = SerpApiRequest(query="kfz", gl="de", hl="de", google_domain="google.com", num_results=10)
    results = await serp_service.search(request)
    assert results.organic_results

@pytest.mark.asyncio(scope="session")
async def test_get_autocomplete_suggestions(serp_service: SerpService) -> None:
    request = SerpApiKeywordRequest(query="kfz", gl="de", hl="de", google_domain="google.com")
    results = await serp_service.get_autocomplete_suggestions(request)
    assert results.keywords
    print(results.keywords)