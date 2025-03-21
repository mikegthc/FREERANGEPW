"""Tests for keyword tasks."""
import pytest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy import select, delete
from src.app.core.worker.tasks.keyword_tasks import get_related_keywords_semrush
from src.app.models.seo import Brief, BriefKeyword, Keyword
from src.app.services.semrush_service import SemrushKeywordResponse
from arq.worker import Retry


@pytest.fixture
async def mock_semrush_service():
    """Create a mock Semrush service."""
    mock_service = AsyncMock()
    mock_service.get_related_keywords.return_value = SemrushKeywordResponse(
        data=[
            {
                "keyword": "test keyword 1",
                "volume": 1000,
                "kd": 50,
                "intents": "01"
            },
            {
                "keyword": "test keyword 2",
                "volume": 500,
                "kd": 30,
                "intents": "02"
            },
            {
                "keyword": "branded keyword",  # Should be filtered out
                "volume": 200,
                "kd": 20,
                "intents": "03"
            }
        ],
        error=None
    )
    return mock_service


@pytest.mark.asyncio
async def test_get_related_keywords_success(test_brief, mock_semrush_service):
    """Test successful keyword retrieval and processing."""
    # Setup mock worker context
    ctx = {"semrush_service": mock_semrush_service}
    
    # Execute function
    result = await get_related_keywords_semrush(ctx, test_brief.id)
    
    # Verify success message
    assert "Successfully processed" in result
    
    # Verify database state
    async with async_session() as session:
        # Check brief metadata
        brief = await session.get(Brief, test_brief.id)
        assert brief.brief_metadata["semrush_keywords_status"] == "completed"
        assert "semrush_keywords_stats" in brief.brief_metadata
        
        # Check keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        
        assert len(keywords) == 2  # Branded keyword should be filtered out
        for keyword in keywords:
            assert keyword.source == "semrush"
            assert not keyword.is_primary
            assert not keyword.suggested


@pytest.mark.asyncio
async def test_get_related_keywords_api_error(test_brief):
    """Test handling of API errors."""
    # Setup mock service with error
    mock_service = AsyncMock()
    mock_service.get_related_keywords.return_value = SemrushKeywordResponse(
        data=[],
        error="API quota exceeded"
    )
    ctx = {"semrush_service": mock_service}
    
    # Execute and verify retry is triggered
    with pytest.raises(Retry):
        await get_related_keywords_semrush(ctx, test_brief.id)
    
    # Verify error state in metadata
    async with async_session() as session:
        brief = await session.get(Brief, test_brief.id)
        assert brief.brief_metadata["semrush_keywords_status"] == "error"
        assert "API quota exceeded" in brief.brief_metadata["semrush_keywords_error"]


@pytest.mark.asyncio
async def test_get_related_keywords_batch_processing(test_brief, mock_semrush_service):
    """Test batch processing with a large number of keywords."""
    # Modify mock service to return many keywords
    large_keyword_list = [
        {
            "keyword": f"test keyword {i}",
            "volume": 100 * i,
            "kd": i % 100,
            "intents": "01"
        }
        for i in range(1, 201)  # 200 keywords
    ]
    mock_semrush_service.get_related_keywords.return_value = SemrushKeywordResponse(
        data=large_keyword_list,
        error=None
    )
    ctx = {"semrush_service": mock_semrush_service}
    
    # Execute function
    result = await get_related_keywords_semrush(ctx, test_brief.id)
    
    # Verify success
    assert "Successfully processed" in result
    
    # Verify all keywords were processed
    async with async_session() as session:
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert len(keywords) == 200


@pytest.mark.asyncio
async def test_get_related_keywords_database_error(test_brief, mock_semrush_service):
    """Test handling of database errors with retry logic."""
    # Mock session to simulate database error
    with patch('src.app.core.worker.tasks.keyword_tasks.get_db_session') as mock_session:
        # Make the first attempt fail, then succeed
        mock_session.side_effect = [
            SQLAlchemyError("Database error"),  # First attempt fails
            AsyncMock()  # Second attempt succeeds
        ]
        
        ctx = {"semrush_service": mock_semrush_service}
        
        # Should raise Retry
        with pytest.raises(Retry):
            await get_related_keywords_semrush(ctx, test_brief.id)


@pytest.mark.asyncio
async def test_get_related_keywords_cleanup(test_brief, mock_semrush_service):
    """Test cleanup after successful processing."""
    ctx = {"semrush_service": mock_semrush_service}
    
    # Execute function
    await get_related_keywords_semrush(ctx, test_brief.id)
    
    # Clean up created data
    async with async_session() as session:
        # Get keyword IDs
        stmt = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keyword_ids = result.scalars().all()
        
        # Delete associations first
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        # Then delete keywords
        if keyword_ids:
            await session.execute(delete(Keyword).where(Keyword.id.in_(keyword_ids)))
            await session.commit() 