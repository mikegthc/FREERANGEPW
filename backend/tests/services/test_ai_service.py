import pytest
from src.app.services.ai_service import (
    AIService,
    KeywordExtractionRequest,
    KeywordExtractionResponse,
    KeywordGenerationRequest,
    KeywordGenerationResponse,
    KeywordEmbeddingRequest,
    KeywordEmbeddingResponse,
    KeywordIntentRequest,
    KeywordIntentResponse
)

@pytest.fixture(scope="module")
def ai_service() -> AIService:
    return AIService()

@pytest.mark.asyncio(loop_scope="module")
async def test_seeded_generation(ai_service: AIService) -> None:
    request = KeywordGenerationRequest(
        seed_keyword="versicherung",
        language="de",
        keyword_intent="1"
    )
    response = await ai_service.generate_keywords_from_seed(request)
    assert response.keywords
    print(len(response.keywords))

@pytest.mark.asyncio(loop_scope="module")
async def test_keyword_embeddings(ai_service: AIService) -> None:
    request = KeywordEmbeddingRequest(
        keywords=["versicherung", "rechtsanwalt"],
        focus_keyword="versicherung"
    )
    response = await ai_service.get_keyword_embeddings(request)
    assert response.similarity_scores
    assert len(response.similarity_scores) == len(request.keywords)

@pytest.mark.asyncio(loop_scope="module")
async def test_keyword_extraction(ai_service: AIService) -> None:
    request = KeywordExtractionRequest(
        content="Versicherung ist eine wichtige Voraussetzung für eine erfolgreiche Unternehmenswirtschaft.",
        language="de",
        max_keywords=10,
        focus_keyword="versicherung",
    )
    response = await ai_service.extract_keywords(request)
    assert response.keywords
    print(response.keywords)

@pytest.mark.asyncio(loop_scope="module")
async def test_keyword_intents(ai_service: AIService) -> None:
    request = KeywordIntentRequest(
        keywords=["versicherung", "rechtsanwalt"],
        language="de"
    )
    response = await ai_service.get_keyword_intents(request)
    assert response.intents
    print(response.intents)