#!/usr/bin/env python3
"""Test script for AI service functionality."""
import asyncio
import logging
import sys
import os
from pathlib import Path
from datetime import datetime, UTC

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from src.app.core.config import settings
from src.app.services.ai_service import AIService, KeywordExtractionRequest, KeywordExtractionResponse

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_ai_service.log')
    ]
)
logger = logging.getLogger(__name__)

# Test content in different languages
TEST_CONTENTS = {
    "en": """
    Digital Marketing Strategies for E-commerce
    
    In today's competitive online marketplace, effective digital marketing is crucial for e-commerce success. 
    Search engine optimization (SEO) plays a vital role in increasing visibility and driving organic traffic. 
    Content marketing, combined with social media engagement, helps build brand awareness and customer loyalty.
    
    Key aspects include:
    - Keyword research and optimization
    - Quality content creation
    - Social media marketing
    - Email marketing campaigns
    - Analytics and performance tracking
    
    E-commerce businesses must adapt to changing consumer behaviors and technological advancements.
    Mobile optimization and fast loading speeds are essential for user experience.
    """,
    
    "de": """
    Digitale Marketing-Strategien für E-Commerce
    
    Im heutigen wettbewerbsintensiven Online-Markt ist effektives digitales Marketing entscheidend für den E-Commerce-Erfolg.
    Suchmaschinenoptimierung (SEO) spielt eine wichtige Rolle bei der Steigerung der Sichtbarkeit und des organischen Traffics.
    Content-Marketing in Kombination mit Social-Media-Engagement hilft beim Aufbau von Markenbewusstsein und Kundenbindung.
    
    Wichtige Aspekte sind:
    - Keyword-Recherche und -Optimierung
    - Erstellung hochwertiger Inhalte
    - Social-Media-Marketing
    - E-Mail-Marketing-Kampagnen
    - Analyse und Leistungsverfolgung
    
    E-Commerce-Unternehmen müssen sich an veränderte Verbrauchergewohnheiten und technologische Entwicklungen anpassen.
    Mobile Optimierung und schnelle Ladezeiten sind für die Benutzererfahrung unerlässlich.
    """
}

async def test_keyword_extraction(mock: bool = False):
    """Test keyword extraction functionality."""
    logger.info(f"Testing keyword extraction with {'mock' if mock else 'real'} API")
    
    ai_service = AIService(mock=mock)
    
    for lang, content in TEST_CONTENTS.items():
        logger.info(f"\nTesting {lang.upper()} content:")
        logger.info("=" * 50)
        
        # Test with focus keyword
        focus_keyword = "digital marketing" if lang == "en" else "digitales marketing"
        request = KeywordExtractionRequest(
            content=content,
            language=lang,
            max_keywords=10,
            focus_keyword=focus_keyword
        )
        
        try:
            response = await ai_service.extract_keywords(request)
            
            if response.error:
                logger.error(f"Error in keyword extraction: {response.error}")
            else:
                logger.info(f"Successfully extracted {len(response.keywords)} keywords:")
                for kw in response.keywords:
                    logger.info(f"- {kw['keyword']}: score={kw['relevance_score']:.2f}, freq={kw['frequency']}, context='{kw['context']}'")
            
        except Exception as e:
            logger.error(f"Exception during keyword extraction: {str(e)}")
            raise
        
        # Test without focus keyword
        request = KeywordExtractionRequest(
            content=content,
            language=lang,
            max_keywords=10
        )
        
        try:
            response = await ai_service.extract_keywords(request)
            
            if response.error:
                logger.error(f"Error in keyword extraction (no focus): {response.error}")
            else:
                logger.info(f"\nSuccessfully extracted {len(response.keywords)} keywords (no focus):")
                for kw in response.keywords:
                    logger.info(f"- {kw['keyword']}: score={kw['relevance_score']:.2f}, freq={kw['frequency']}, context='{kw['context']}'")
            
        except Exception as e:
            logger.error(f"Exception during keyword extraction (no focus): {str(e)}")
            raise

async def test_error_cases():
    """Test error handling in the AI service."""
    logger.info("\nTesting error cases:")
    logger.info("=" * 50)
    
    ai_service = AIService()
    
    # Test with empty content
    try:
        request = KeywordExtractionRequest(
            content="",  # This should fail validation
            language="en",
            max_keywords=10
        )
        logger.error("Empty content validation failed")
    except Exception as e:
        logger.info(f"✅ Empty content correctly rejected: {str(e)}")
    
    # Test with invalid language
    try:
        request = KeywordExtractionRequest(
            content="Some content",
            language="invalid",  # This should fail validation
            max_keywords=10
        )
        logger.error("Invalid language validation failed")
    except Exception as e:
        logger.info(f"✅ Invalid language correctly rejected: {str(e)}")
    
    # Test with too many keywords
    try:
        request = KeywordExtractionRequest(
            content="Some content",
            language="en",
            max_keywords=100  # This should fail validation
        )
        logger.error("Invalid max_keywords validation failed")
    except Exception as e:
        logger.info(f"✅ Invalid max_keywords correctly rejected: {str(e)}")

async def main():
    """Run all tests."""
    try:
        # First run with mock API
        logger.info("\n=== Testing with Mock API ===")
        await test_keyword_extraction(mock=True)
        
        # Then run with real API if key is available
        if settings.OPENAI_API_KEY:
            logger.info("\n=== Testing with Real OpenAI API ===")
            await test_keyword_extraction(mock=False)
        else:
            logger.warning("\nSkipping real API test - no OpenAI API key found")
        
        # Test error cases
        await test_error_cases()
        
        logger.info("\n✅ All tests completed successfully")
        
    except Exception as e:
        logger.error(f"\n❌ Tests failed: {str(e)}")
        raise e

if __name__ == "__main__":
    # Fix OpenAI model name if needed
    if settings.OPENAI_MODEL == "gpt-4o-mini":
        logger.warning("Fixing incorrect model name in settings")
        settings.OPENAI_MODEL = "gpt-4o"
    
    asyncio.run(main()) 