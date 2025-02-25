import pytest
import redis.asyncio as redis
from unittest.mock import AsyncMock, patch, MagicMock

from src.app.core.worker.task_chain import BriefTaskChain, TaskChainState


@pytest.mark.asyncio
async def test_brief_task_chain_state_property():
    """Test that the state property works correctly for backward compatibility."""
    # Create a task chain with the brief_id
    task_chain = BriefTaskChain(brief_id=123)
    
    # Check that the state property returns a TaskChainState object
    state = task_chain.state
    assert isinstance(state, TaskChainState)
    # Check that the default tasks are present
    expected_tasks = {
        'tracked_pages': False,
        'serp_search': False,
        'competitor_scraping': False,
        'content_analysis': False,
        'keyword_extraction': False
    }
    assert state.tasks == expected_tasks
    assert state.errors == []
    assert state.current_task is None


@pytest.mark.asyncio
async def test_brief_task_chain_is_complete():
    """Test that the is_complete method works correctly with Redis."""
    # Create a mock Redis client
    mock_redis = AsyncMock(spec=redis.Redis)
    
    # Create a task chain with the brief_id
    task_chain = BriefTaskChain(brief_id=123)
    
    # Create a mock pipeline
    mock_pipeline = AsyncMock()
    mock_redis.pipeline.return_value = mock_pipeline
    
    # Set up the task chain data to return from get_task_chain
    complete_task_chain = {
        "tasks": {
            "tracked_pages": True,
            "serp_search": True, 
            "competitor_scraping": True,
            "content_analysis": True,
            "keyword_extraction": True
        },
        "errors": []
    }
    
    # Mock the get_task_chain method to return our test data
    with patch.object(task_chain, 'get_task_chain', return_value=complete_task_chain):
        # Check that is_complete returns True when all tasks are complete
        is_complete = await task_chain.is_complete(redis=mock_redis)
        assert is_complete is True
    
    # Now mock some incomplete tasks
    incomplete_task_chain = {
        "tasks": {
            "tracked_pages": True,
            "serp_search": False, 
            "competitor_scraping": False,
            "content_analysis": False,
            "keyword_extraction": False
        },
        "errors": []
    }
    
    # Mock the get_task_chain method to return our test data
    with patch.object(task_chain, 'get_task_chain', return_value=incomplete_task_chain):
        # Check that is_complete returns False when not all tasks are complete
        is_complete = await task_chain.is_complete(redis=mock_redis)
        assert is_complete is False
    
    # Now mock some errors
    error_task_chain = {
        "tasks": {
            "tracked_pages": True,
            "serp_search": True, 
            "competitor_scraping": True,
            "content_analysis": True,
            "keyword_extraction": True
        },
        "errors": [{"task": "serp_search", "error": "Test error", "timestamp": "2023-01-01T00:00:00"}]
    }
    
    # Mock the get_task_chain method to return our test data
    with patch.object(task_chain, 'get_task_chain', return_value=error_task_chain):
        # Check that is_complete returns False when there are errors
        is_complete = await task_chain.is_complete(redis=mock_redis)
        assert is_complete is False


@pytest.mark.asyncio
async def test_redis_operations():
    """Test Redis operations with proper connection handling."""
    # Create a mock Redis client
    mock_redis = AsyncMock(spec=redis.Redis)
    
    # Create a task chain with the brief_id
    task_chain = BriefTaskChain(brief_id=123)
    
    # Mock pipeline and its execution
    mock_pipeline = AsyncMock()
    mock_redis.pipeline.return_value = mock_pipeline
    
    # Set up the pipeline execute method to return appropriate values for different calls
    # First call in update_task_status returns [None, None] for tasks and errors
    # Second call in update_task_status returns [] for the update operation
    mock_pipeline.execute.side_effect = [
        [None, None],  # First call - get tasks and errors
        [],            # Second call - update tasks and errors
    ]
    
    # Test mark_task_complete
    result = await task_chain.mark_task_complete(mock_redis, 'tracked_pages')
    assert result is True
    
    # Verify Redis operations were called correctly
    mock_redis.pipeline.assert_called()
    assert mock_pipeline.execute.call_count >= 1
    
    # Reset the mock for the next test
    mock_pipeline.reset_mock()
    mock_pipeline.execute.side_effect = [
        [None, None],  # First call - get tasks and errors
        [],            # Second call - update tasks and errors
    ]
    
    # Test add_error
    error_message = "Test error message"
    result = await task_chain.add_error(mock_redis, 'serp_search', error_message)
    assert result is True
    
    # Reset the mock for the next test
    mock_pipeline.reset_mock()
    mock_pipeline.execute.side_effect = [
        [],            # For set_current_task
    ]
    
    # Test set_current_task
    result = await task_chain.set_current_task(mock_redis, 'content_analysis')
    assert result is True
    
    # Test to_dict
    mock_task_chain = {
        "tasks": {"tracked_pages": True, "serp_search": False},
        "errors": []
    }
    with patch.object(task_chain, 'get_task_chain', return_value=mock_task_chain):
        task_dict = await task_chain.to_dict(mock_redis)
        assert "progress" in task_dict
        assert task_dict["progress"] == 50  # 1 of 2 tasks complete = 50% 