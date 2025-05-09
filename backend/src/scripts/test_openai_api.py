#!/usr/bin/env python
"""Test script for querying (Azure) OpenAI using AIService."""
import asyncio
from loguru import logger
from src.app.core.config import Settings

settings = Settings()

from src.app.services.ai_service import AIService

# Set OPENAI_API_TYPE to 'azure' or 'openai' in /backend/.env to select provider

async def test_openai_query():
    """Test OpenAI query using AIService."""
    # Initialize the AIService
    async with AIService() as ai_service:
        # Create a simple prompt
        messages = [
            {"role": "system", "content": "You are an expert in SEO and multilingual keyword research."},
            {"role": "user", "content": "Create a semantic keyword cluster for 'Search Engine Optimization' in German. Include main terms and maximum 5related phrases."}
        ]
        
        # Call the OpenAI API
        try:
            response = await ai_service.create_chat_completion(
                messages=messages,
                temperature=0.7
            )
            
            # Extract and print the response
            content = response.choices[0].message.content
            print(f"\n--- OpenAI Response using {settings.OPENAI_API_TYPE} model {settings.OPENAI_MODEL} ---")
            print(content)
            
        except Exception as e:
            logger.error(f"Error querying OpenAI: {e}")
            print(f"Error: {e}")


if __name__ == "__main__":
    # Run the async function
    asyncio.run(test_openai_query())