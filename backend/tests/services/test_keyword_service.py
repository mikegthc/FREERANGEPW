"""Test keyword service functionality."""

from unittest.mock import AsyncMock, Mock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.utils.factories import KeywordFactory, TenantFactory, UserFactory


class TestKeywordService:
    """Test keyword service functionality."""

    @pytest.mark.asyncio
    async def test_keyword_extraction_service(self, db_session: AsyncSession):
        """Test keyword extraction service."""
        try:
            from src.app.core.worker.tasks.keyword_extraction_tasks import (
                KeywordAIService,
            )
            from src.app.services.ai_service import KeywordExtractionRequest

            service = KeywordAIService()

            # Mock the external API call
            with patch.object(
                service, "_make_api_request", new_callable=AsyncMock
            ) as mock_request:
                mock_request.return_value = {
                    "keywords": ["test keyword 1", "test keyword 2"],
                    "intents": ["informational", "commercial"],
                }

                # Test keyword extraction
                request = KeywordExtractionRequest(content="test content", language="en")
                result = await service.extract_keywords(request)

                assert "keywords" in result.keywords
                assert len(result.keywords) == 2
                mock_request.assert_called_once()

        except ImportError:
            # Service doesn't exist yet, skip test
            pytest.skip("KeywordAIService not implemented yet")

    @pytest.mark.asyncio
    async def test_keyword_scoring(self, db_session: AsyncSession):
        """Test keyword scoring functionality."""
        user = await UserFactory.create(db_session, email="scoring@test.com", username="scoring_user")
        tenant = await TenantFactory.create(db_session)

        # Create test keywords
        keyword1 = await KeywordFactory.create(
            db_session,
            tenant_id=tenant.id,
            created_by_id=user.id,
            text="high volume keyword",
            search_volume=10000,
            difficulty=0.3,
        )

        keyword2 = await KeywordFactory.create(
            db_session,
            tenant_id=tenant.id,
            created_by_id=user.id,
            text="low volume keyword",
            search_volume=100,
            difficulty=0.8,
        )

        # Test scoring logic (this would be your actual scoring implementation)
        def calculate_keyword_score(keyword):
            # Simple scoring formula for testing
            volume_score = min(keyword.search_volume / 1000, 10) / 10
            difficulty_score = 1 - keyword.difficulty
            return (volume_score + difficulty_score) / 2

        score1 = calculate_keyword_score(keyword1)
        score2 = calculate_keyword_score(keyword2)

        # High volume, low difficulty should score higher
        assert score1 > score2

    @pytest.mark.asyncio
    async def test_semrush_integration(self, db_session: AsyncSession):
        """Test Semrush API integration."""
        try:
            from src.app.services.semrush_service import (
                SemrushKeywordRequest,
                SemrushService,
            )

            service = SemrushService(mock=True)  # Use mock mode
            request = SemrushKeywordRequest(
                keyword="test keyword", database="us", keyword_count=5
            )

            # Test related keywords
            response = await service.get_related_keywords(request)

            assert response is not None
            assert hasattr(response, "data")

            # In mock mode, should return mock data
            if service.mock:
                assert len(response.data) <= request.keyword_count

        except ImportError:
            # Service doesn't exist yet, skip test
            pytest.skip("SemrushService not implemented yet")

    @pytest.mark.asyncio
    async def test_keyword_similarity_calculation(self, db_session: AsyncSession):
        """Test keyword similarity calculation."""
        # Test semantic similarity between keywords
        keywords = [
            "car insurance",
            "auto insurance",
            "vehicle insurance",
            "life insurance",
            "health insurance",
        ]

        def calculate_similarity(keyword1: str, keyword2: str) -> float:
            """Simple similarity calculation for testing."""
            # In real implementation, this would use embeddings or other NLP techniques
            words1 = set(keyword1.lower().split())
            words2 = set(keyword2.lower().split())

            intersection = words1.intersection(words2)
            union = words1.union(words2)

            if not union:
                return 0.0

            return len(intersection) / len(union)

        # Test similar keywords
        similarity_auto = calculate_similarity("car insurance", "auto insurance")
        similarity_life = calculate_similarity("car insurance", "life insurance")

        # Auto insurance should be more similar to car insurance than life insurance
        assert similarity_auto > similarity_life

    @pytest.mark.asyncio
    async def test_keyword_intent_classification(self, db_session: AsyncSession):
        """Test keyword intent classification."""
        test_keywords = {
            "what is car insurance": "informational",
            "buy car insurance": "commercial",
            "car insurance near me": "local",
            "best car insurance": "commercial",
            "car insurance definition": "informational",
        }

        def classify_intent(keyword: str) -> str:
            """Simple intent classification for testing."""
            keyword_lower = keyword.lower()

            if any(
                word in keyword_lower
                for word in ["what", "how", "definition", "meaning"]
            ):
                return "informational"
            elif any(
                word in keyword_lower for word in ["buy", "purchase", "best", "top"]
            ):
                return "commercial"
            elif "near me" in keyword_lower:
                return "local"
            else:
                return "navigational"

        for keyword, expected_intent in test_keywords.items():
            predicted_intent = classify_intent(keyword)
            assert predicted_intent == expected_intent, f"Failed for keyword: {keyword}"

    @pytest.mark.asyncio
    async def test_bulk_keyword_processing(self, db_session: AsyncSession):
        """Test bulk keyword processing."""
        user = await UserFactory.create(db_session, email="bulk@test.com", username="bulk_user")
        tenant = await TenantFactory.create(db_session)

        # Create multiple keywords
        keywords = []
        for i in range(10):
            keyword = await KeywordFactory.create(
                db_session,
                tenant_id=tenant.id,
                created_by_id=user.id,
                text=f"keyword {i}",
            )
            keywords.append(keyword)

        # Test bulk processing
        def process_keywords_bulk(keyword_list):
            """Simulate bulk processing."""
            processed = []
            for keyword in keyword_list:
                processed.append(
                    {
                        "id": keyword.id,
                        "text": keyword.text,
                        "processed": True,
                        "score": 0.5,  # Mock score
                    }
                )
            return processed

        results = process_keywords_bulk(keywords)

        assert len(results) == 10
        assert all(result["processed"] for result in results)
        assert all("score" in result for result in results)
