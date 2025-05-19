import pytest
import os
import base64
import json
from typing import List, Dict
from unittest.mock import Mock, patch
from loguru import logger

from src.app.services.google_ads_service import GoogleAdsService
from src.app.core.config import settings

# Integration test with Google Ads API
@pytest.mark.asyncio
async def test_google_ads_keywords():
    """Integration test for getting real keyword suggestions from Google Ads"""
    # Verify required environment variables are present
    # required_vars = [
    #     'GOOGLE_ADS_JSON_KEY_BASE64',
    #     'GOOGLE_ADS_IMPERSONATED_EMAIL',
    #     'GOOGLE_ADS_DEVELOPER_TOKEN',
    #     'GOOGLE_ADS_LOGIN_CUSTOMER_ID',
    #     'GOOGLE_ADS_CUSTOMER_ID'
    # ]
    
    # missing_vars = [var for var in required_vars if not os.getenv(var)]
    # if missing_vars:
    #     pytest.skip(f"Missing required environment variables: {', '.join(missing_vars)}")

    # Verify base64 JSON key content is valid
    try:
        json_key_base64 = settings.GOOGLE_ADS_JSON_KEY_BASE64
        json_key_content = base64.b64decode(json_key_base64).decode('utf-8')
        json.loads(json_key_content)  # Validate JSON format
    except Exception as e:
        # pytest.skip(f"Invalid base64 or JSON key content: {str(e)}")
        logger.error(f"Invalid base64 or JSON key content: {str(e)}")

    # Initialize the service
    google_ads_service = GoogleAdsService()
    
    # Get the Google Ads client
    
    if not google_ads_service.client:
        logger.error("Failed to create Google Ads client")
        # pytest.skip("Failed to create Google Ads client")

    try:
        keywords = await google_ads_service.get_keyword_ideas(
            customer_id=settings.GOOGLE_ADS_CUSTOMER_ID,
            language="de",
            keyword_texts="lkw versicherung",
            page_url="https://www.allianz.de/business/lkw-versicherung/",
            country_code="DE"
        )

        for idea in keywords:
            competition_value = idea.keyword_idea_metrics.competition.name
            print(
                f'Keyword idea text "{idea.text}" has '
                f'"{idea.keyword_idea_metrics.avg_monthly_searches}" '
                f'average monthly searches and "{competition_value}" '
                "competition.\n"
            )        

        assert keywords is not None
        #assert len(keywords) > 0
        
    except Exception as e:
        logger.error(f"Error getting keywords: {str(e)}")
        raise