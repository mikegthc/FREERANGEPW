#!/usr/bin/env python3
"""Test script for SERP service functionality."""
import asyncio
import logging
import sys
import os
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from src.app.core.config import settings
from src.app.services.serp_service import SerpService, SerpApiRequest, SerpApiResponse

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_serp_service.log')
    ]
)
logger = logging.getLogger(__name__)

# Test queries for different countries and languages
TEST_QUERIES = [
    {
        "query": "digital marketing",
        "gl": "US",
        "hl": "en",
        "google_domain": "google.us",
        "num_results": 2
    },
    {
        "query": "digitales marketing",
        "gl": "DE",
        "hl": "de",
        "google_domain": "google.de",
        "num_results": 2
    }
]

async def test_serp_search(mock: bool = False):
    """Test SERP search functionality."""
    logger.info(f"Testing SERP search with {'mock' if mock else 'real'} API")
    
    serp_service = SerpService(mock=mock)
    
    for query_data in TEST_QUERIES:
        logger.info(f"\nTesting {query_data['gl']} search in {query_data['hl']}:")
        logger.info("=" * 50)
        
        request = SerpApiRequest(**query_data)
        
        try:
            response = await serp_service.search(request)
            
            if response.error:
                logger.error(f"Error in SERP search: {response.error}")
            else:
                logger.info(f"Successfully found {len(response.organic_results)} results:")
                for i, result in enumerate(response.organic_results, 1):
                    logger.info(f"Result {i}:")
                    logger.info(f"- Title: {result.get('title', 'N/A')}")
                    logger.info(f"- URL: {result.get('link', 'N/A')}")
                    logger.info(f"- Snippet: {result.get('snippet', 'N/A')[:100]}...")
            
        except Exception as e:
            logger.error(f"Exception during SERP search: {str(e)}")
            raise
            
    await serp_service.close()

async def test_error_cases():
    """Test error handling in the SERP service."""
    logger.info("\nTesting error cases:")
    logger.info("=" * 50)
    
    # Test with invalid country code
    try:
        request = SerpApiRequest(
            query="test",
            gl="INVALID",  # This should fail validation
            hl="en",
            google_domain="google.com",
            num_results=2
        )
        logger.error("Invalid country code validation failed")
    except Exception as e:
        logger.info(f"✅ Invalid country code correctly rejected: {str(e)}")
    
    # Test with invalid language code
    try:
        request = SerpApiRequest(
            query="test",
            gl="US",
            hl="invalid",  # This should fail validation
            google_domain="google.com",
            num_results=2
        )
        logger.error("Invalid language code validation failed")
    except Exception as e:
        logger.info(f"✅ Invalid language code correctly rejected: {str(e)}")
    
    # Test with invalid domain
    try:
        request = SerpApiRequest(
            query="test",
            gl="US",
            hl="en",
            google_domain="invalid",  # This should fail validation
            num_results=2
        )
        logger.error("Invalid domain validation failed")
    except Exception as e:
        logger.info(f"✅ Invalid domain correctly rejected: {str(e)}")
    
    # Test with too many results
    try:
        request = SerpApiRequest(
            query="test",
            gl="US",
            hl="en",
            google_domain="google.com",
            num_results=101  # This should fail validation
        )
        logger.error("Invalid num_results validation failed")
    except Exception as e:
        logger.info(f"✅ Invalid num_results correctly rejected: {str(e)}")

async def main():
    """Run all tests."""
    try:
        # First run with mock API
        logger.info("\n=== Testing with Mock API ===")
        await test_serp_search(mock=True)
        
        # Then run with real API if key is available
        if settings.SERPAPI_KEY:
            logger.info("\n=== Testing with Real SERP API ===")
            await test_serp_search(mock=False)
        else:
            logger.warning("\nSkipping real API test - no SERP API key found")
        
        # Test error cases
        await test_error_cases()
        
        logger.info("\n✅ All tests completed successfully")
        
    except Exception as e:
        logger.error(f"\n❌ Tests failed: {str(e)}")
        raise e

if __name__ == "__main__":
    asyncio.run(main()) 