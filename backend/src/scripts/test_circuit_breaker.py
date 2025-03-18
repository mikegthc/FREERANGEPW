#!/usr/bin/env python3
"""
Test script for circuit breaker functionality with OpenAI API.
This will help diagnose how the circuit breaker handles timeouts.
"""

import asyncio
import os
import time
import sys
from typing import List, Dict, Any

# Add the project root to the path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from loguru import logger
from openai import AsyncOpenAI
from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker

# Configure logger
logger.remove()
logger.add(sys.stdout, level="INFO", colorize=True, 
           format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>")


async def test_successful_request(circuit_breaker: CircuitBreaker) -> None:
    """Test a successful request through the circuit breaker."""
    logger.info("Testing successful request through circuit breaker")
    
    client = AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY,
        timeout=30.0
    )
    
    try:
        start = time.time()
        result = await circuit_breaker.execute(
            client.chat.completions.create,
            model=settings.OPENAI_MODEL,
            messages=[{"role": "user", "content": "Say hello world"}],
            temperature=0.7
        )
        duration = time.time() - start
        
        logger.info(f"✅ Successful request completed in {duration:.2f}s")
        logger.info(f"Response: {result.choices[0].message.content}")
        
    except Exception as e:
        logger.error(f"❌ Request failed: {type(e).__name__}: {e}")


async def test_timeout_request(circuit_breaker: CircuitBreaker) -> None:
    """Test a request that will timeout."""
    logger.info("Testing timeout request through circuit breaker")
    
    # Create a very short timeout to force a timeout
    circuit_breaker.timeout = 0.001  # 1ms timeout
    
    client = AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY,
        timeout=0.001  # 1ms timeout to force a timeout
    )
    
    try:
        start = time.time()
        result = await circuit_breaker.execute(
            client.chat.completions.create,
            model=settings.OPENAI_MODEL,
            messages=[{"role": "user", "content": "Say hello world" * 100}],  # Make it longer to increase chance of timeout
            temperature=0.7
        )
        duration = time.time() - start
        
        logger.info(f"✅ Request completed in {duration:.2f}s (unexpected)")
        logger.info(f"Response: {result.choices[0].message.content}")
        
    except Exception as e:
        duration = time.time() - start
        logger.info(f"❌ Request timed out as expected after {duration:.2f}s: {type(e).__name__}: {e}")


async def test_multiple_requests(circuit_breaker: CircuitBreaker, count: int = 3) -> None:
    """Test multiple requests in sequence to test circuit breaker state."""
    logger.info(f"Testing {count} sequential requests through circuit breaker")
    
    # Set a very short timeout for first request, then normal timeout for others
    circuit_breaker.timeout = 0.001  # 1ms timeout for first request
    
    client = AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY
    )
    
    for i in range(count):
        logger.info(f"Request {i+1}/{count}")
        
        if i == 0:
            # First request should timeout
            client.timeout = 0.001
            message = "This should timeout" * 100
        else:
            # Subsequent requests should succeed if circuit not open
            client.timeout = 30.0 
            circuit_breaker.timeout = 30.0
            message = "This should succeed"
            
        try:
            start = time.time()
            result = await circuit_breaker.execute(
                client.chat.completions.create,
                model=settings.OPENAI_MODEL,
                messages=[{"role": "user", "content": message}],
                temperature=0.7
            )
            duration = time.time() - start
            
            logger.info(f"✅ Request {i+1} completed in {duration:.2f}s")
            
        except Exception as e:
            duration = time.time() - start
            logger.info(f"❌ Request {i+1} failed after {duration:.2f}s: {type(e).__name__}: {e}")
            
        # Check circuit breaker state
        logger.info(f"Circuit breaker state: {circuit_breaker._state.value}")
        logger.info(f"Failure count: {circuit_breaker._failure_count}")
        
        # Add delay between requests
        await asyncio.sleep(2)


async def run_tests():
    """Run circuit breaker tests."""
    logger.info("🔍 Starting circuit breaker tests")
    
    # Create a circuit breaker
    circuit_breaker = CircuitBreaker(
        name="test-openai",
        failure_threshold=3,
        recovery_timeout=5,
        timeout=30.0
    )
    
    # Test 1: Successful request
    await test_successful_request(circuit_breaker)
    await asyncio.sleep(2)
    
    # Test 2: Timeout request
    await test_timeout_request(circuit_breaker)
    await asyncio.sleep(2)
    
    # Test 3: Multiple requests
    await test_multiple_requests(circuit_breaker, 5)
    
    logger.info("🏁 Circuit breaker tests completed")
    
    
if __name__ == "__main__":
    asyncio.run(run_tests()) 