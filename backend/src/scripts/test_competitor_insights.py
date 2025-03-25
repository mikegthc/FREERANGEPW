#!/usr/bin/env python
"""Simple test for competitor insights functionality."""

from src.app.services.ai_service import AIService, CompetitorInsightRequest
import asyncio
from loguru import logger

async def test_competitor_insights():
    """Test the competitor insights functionality with mock data."""
    logger.info("Testing competitor insights with mock data")
    
    # Initialize AI service with mock mode
    ai_service = AIService(mock=True)
    
    # Create a test request
    request = CompetitorInsightRequest(
        url='https://example.com',
        domain='example.com',
        content='This is some test content for a competitor page.',
        language='en'
    )
    
    # Test the mock implementation
    response = await ai_service.generate_competitor_insights(request)
    
    logger.info("Mock insight test result:")
    logger.info(f"Language: {response.insights['language']}")
    logger.info(f"Has analysis: {'analysis' in response.insights}")
    logger.info(f"Analysis strengths: {response.insights.get('analysis', {}).get('strengths', [])}")
    logger.info(f"Legacy format: {response.insights.get('legacy_format', False)}")
    logger.info(f"Is error: {response.error is not None}")
    
    logger.success("Test completed successfully!")
    
    return response

if __name__ == "__main__":
    asyncio.run(test_competitor_insights()) 