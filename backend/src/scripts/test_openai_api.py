#!/usr/bin/env python3
"""
Test script for OpenAI API connectivity and timeout diagnosis.
This will help diagnose timeouts with OpenAI API calls.
"""

import asyncio
import os
import time
import sys
import json
from datetime import datetime
import traceback
from typing import Dict, Any, List, Optional

# Add the project root to the path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from loguru import logger
from openai import OpenAI, AsyncOpenAI
from openai.types.chat import ChatCompletion

from src.app.core.config import settings
from src.app.services.ai_service import AIService, KeywordExtractionRequest

# Configure logger
logger.remove()
logger.add(sys.stdout, level="INFO", colorize=True, 
           format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>")


async def test_basic_completion(client: AsyncOpenAI, timeout: float = 10.0) -> None:
    """Test a basic OpenAI chat completion with the given timeout."""
    logger.info(f"Testing basic completion with timeout={timeout}s")
    start_time = time.time()
    
    try:
        response = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[{"role": "user", "content": "Say hello world"}],
            temperature=0.7,
            timeout=timeout
        )
        
        duration = time.time() - start_time
        logger.info(f"✅ Basic completion succeeded in {duration:.2f}s")
        logger.info(f"Response: {response.choices[0].message.content}")
        return True
        
    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"❌ Basic completion failed after {duration:.2f}s: {type(e).__name__}: {e}")
        logger.error(traceback.format_exc())
        return False


async def test_keyword_extraction(ai_service: AIService, content: str, timeout: float = 120.0) -> None:
    """Test keyword extraction with the AIService."""
    logger.info(f"Testing keyword extraction with timeout={timeout}s")
    
    # Override the timeout in the circuit breaker execute method
    original_timeout = ai_service.circuit_breaker.timeout
    ai_service.circuit_breaker.timeout = timeout
    
    start_time = time.time()
    
    try:
        request = KeywordExtractionRequest(
            content=content,
            language="en", 
            max_keywords=10,
            focus_keyword="test keyword"
        )
        
        response = await ai_service.extract_keywords(request)
        
        duration = time.time() - start_time
        if response.error:
            logger.error(f"❌ Keyword extraction returned error after {duration:.2f}s: {response.error}")
            return False
        else:
            logger.info(f"✅ Keyword extraction succeeded in {duration:.2f}s")
            logger.info(f"Keywords: {response.keywords}")
            return True
            
    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"❌ Keyword extraction failed after {duration:.2f}s: {type(e).__name__}: {e}")
        logger.error(traceback.format_exc())
        return False
    finally:
        # Restore original timeout
        ai_service.circuit_breaker.timeout = original_timeout


async def test_direct_openai_call(timeout: float = 60.0) -> None:
    """Test direct OpenAI call using their official Python client."""
    logger.info(f"Testing direct OpenAI API call with timeout={timeout}s")
    
    client = AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY,
        timeout=timeout
    )
    
    # Start with a basic test
    logger.info("1. Testing basic completion...")
    basic_success = await test_basic_completion(client, timeout)
    
    # If basic test fails, no need to continue
    if not basic_success:
        logger.error("Basic completion failed. API key or connection issue detected.")
        logger.info(f"API Key (first 5 chars): {settings.OPENAI_API_KEY[:5]}******")
        return
    
    # Test with a longer prompt
    logger.info("2. Testing AI service keyword extraction...")
    
    # Create a sample content of about 1000 words
    sample_content = "This is a test content for keyword extraction. " * 100
    
    # Create AI service
    ai_service = AIService()
    
    # Test keyword extraction
    await test_keyword_extraction(ai_service, sample_content, timeout)
    
    # Test with different timeouts if first test succeeds
    logger.info("3. Testing with different timeout values...")
    
    for test_timeout in [30.0, 60.0, 120.0, 180.0]:
        if test_timeout != timeout:  # Skip if we already tested this timeout
            logger.info(f"Testing with timeout={test_timeout}s")
            await test_keyword_extraction(ai_service, sample_content, test_timeout)
            await asyncio.sleep(2)  # Small delay between tests


async def run_diagnostics():
    """Run a series of diagnostics for OpenAI API."""
    logger.info("🔍 Starting OpenAI API diagnostics")
    logger.info(f"OpenAI Model: {settings.OPENAI_MODEL}")
    logger.info(f"API Key (first 5 chars): {settings.OPENAI_API_KEY[:5]}******")
    
    # Check for proxies
    http_proxy = os.environ.get("HTTP_PROXY")
    https_proxy = os.environ.get("HTTPS_PROXY")
    logger.info(f"HTTP_PROXY: {http_proxy}")
    logger.info(f"HTTPS_PROXY: {https_proxy}")
    
    # Run the tests
    await test_direct_openai_call(60.0)
    
    logger.info("🏁 Diagnostics completed")


if __name__ == "__main__":
    # Run the diagnostics
    asyncio.run(run_diagnostics()) 