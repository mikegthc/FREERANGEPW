#!/usr/bin/env python3
"""
Script to adjust OpenAI timeout settings in the application.
This can be used to update the timeout values in the config or print recommendations.
"""

import sys
import os
import argparse
from typing import Dict

# Add the project root to the path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from loguru import logger
from src.app.core.config import settings

# Configure logger
logger.remove()
logger.add(sys.stdout, level="INFO", colorize=True, 
           format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>")


def check_current_settings():
    """Check and print current timeout settings."""
    logger.info("Current OpenAI API Settings:")
    
    # Find the timeouts in the codebase
    timeouts = {
        "ai_service_timeout": getattr(settings, "OPENAI_TIMEOUT", 120.0),
        "circuit_breaker_timeout": getattr(settings, "CIRCUIT_BREAKER_TIMEOUT", 10.0),
        "model": settings.OPENAI_MODEL,
        "embedding_model": settings.OPENAI_EMBEDDING_MODEL,
        "retry_delay": getattr(settings, "RETRY_DELAY", 10.0)
    }
    
    logger.info(f"Model: {timeouts['model']}")
    logger.info(f"Embedding Model: {timeouts['embedding_model']}")
    logger.info(f"AI Service Timeout: {timeouts['ai_service_timeout']}s")
    logger.info(f"Circuit Breaker Timeout: {timeouts['circuit_breaker_timeout']}s")
    logger.info(f"Retry Delay: {timeouts['retry_delay']}s")
    
    return timeouts


def recommend_settings(timeouts: Dict[str, float]) -> Dict[str, float]:
    """Provide recommended settings based on current values."""
    logger.info("\nRecommended OpenAI API Timeout Settings:")
    
    if timeouts["ai_service_timeout"] < 180.0:
        logger.warning(f"Current AI service timeout ({timeouts['ai_service_timeout']}s) may be too low for large content")
        timeouts["ai_service_timeout"] = 180.0
    
    if timeouts["circuit_breaker_timeout"] < 30.0:
        logger.warning(f"Current circuit breaker timeout ({timeouts['circuit_breaker_timeout']}s) may be too low")
        timeouts["circuit_breaker_timeout"] = 30.0
    
    logger.info(f"Recommended AI Service Timeout: {timeouts['ai_service_timeout']}s")
    logger.info(f"Recommended Circuit Breaker Timeout: {timeouts['circuit_breaker_timeout']}s")
    logger.info(f"Recommended Retry Delay: {timeouts['retry_delay']}s")
    
    # Additional recommendations
    logger.info("\nCode to update timeout values in AIService:")
    logger.info("""
# In src/app/services/ai_service.py - extract_keywords method
try:
    # Set a longer timeout for large content
    completion = await self.circuit_breaker.execute(
        self.client.chat.completions.create,
        model=settings.OPENAI_MODEL,
        messages=[
            {"role": "user", "content": prompt}
        ],
        temperature=0.3,  # Lower temperature for more focused results
        timeout=180.0  # Increase timeout for large content to 3 minutes
    )
except Exception as e:
    # Rest of error handling
    """)
    
    # Recommendation for worker configuration
    logger.info("\nWorker Configuration Changes:")
    logger.info("""
# In src/app/core/worker/constants.py
WAIT_TIMEOUT = 300  # Increase from 60 to 300 seconds
MAX_RETRIES = 5     # Increase from 3 to 5
    """)
    
    return timeouts


def main():
    """Main function to run the script."""
    parser = argparse.ArgumentParser(description="Adjust OpenAI API timeout settings.")
    parser.add_argument("--check", action="store_true", help="Check current settings")
    parser.add_argument("--recommend", action="store_true", help="Recommend settings")
    args = parser.parse_args()
    
    # Always check current settings
    timeouts = check_current_settings()
    
    # Recommend settings if requested
    if args.recommend:
        recommend_settings(timeouts)
    
    # Give summary
    logger.info("\nSummary of Timeout Issues:")
    logger.info("1. TimeoutError in OpenAI calls can happen for large content analysis")
    logger.info("2. Circuit breaker helps prevent cascading failures but may need longer timeouts")
    logger.info("3. Empty error messages often indicate network timeouts or service issues")
    logger.info("4. Recommended fix: Increase timeouts and add better error handling")
    
    logger.info("\nAdditional Steps to Fix Timeouts:")
    logger.info("1. Increase OPENAI_TIMEOUT in settings to 180 seconds")
    logger.info("2. Increase circuit breaker timeout to 60 seconds")
    logger.info("3. Ensure all Redis errors are properly handled with fallbacks")
    logger.info("4. Implement exponential backoff for retries")
    

if __name__ == "__main__":
    main() 