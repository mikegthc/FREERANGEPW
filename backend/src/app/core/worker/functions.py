import asyncio
import logging
from urllib.parse import urlparse

import uvloop
from arq.worker import Worker
from serpapi import GoogleSearch
from sqlalchemy import select

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage

asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


# -------- background tasks --------
async def sample_background_task(ctx: Worker, name: str) -> str:
    await asyncio.sleep(5)
    return f"Task {name} is complete!"


# -------- base functions --------
async def startup(ctx: Worker) -> None:
    logging.info("Worker Started")


async def shutdown(ctx: Worker) -> None:
    logging.info("Worker end")


def extract_domain(url: str) -> str:
    """Simple helper to extract a domain from a URL."""
    parsed_uri = urlparse(url)
    return parsed_uri.netloc


async def serp_api_search(ctx, brief_id: int) -> str:
    """
    ARQ task to perform a SERPAPI search for a Brief.
    Uses the brief's focus_keyword with country and language to query SERPAPI.
    """
    logger = ctx.get("logger", logging.getLogger(__name__))
    
    async with async_session() as session:
        # Retrieve the brief using the provided brief_id
        brief = await session.get(Brief, brief_id)
        if not brief:
            logger.error(f"Brief with id {brief_id} not found")
            return "Brief not found"
        
        # Build parameters for SERPAPI call
        params = {
            "q": brief.focus_keyword,
            "location": f"{brief.country}",  # Country code
            "hl": brief.language,            # Language code
            "api_key": settings.SERPAPI_KEY,
            "engine": "google",              # Specify the search engine
            "google_domain": "google.com",   # Use main Google domain
            "num": 100                       # Get maximum results
        }

        try:
            # Execute the search
            search = GoogleSearch(params)
            results = search.get_dict()

            # Create a new SerpQuery record
            serp_query = SerpQuery(
                brief_id=brief_id,
                query=brief.focus_keyword,
                location=brief.country,
                language=brief.language,
                device="desktop"
            )
            session.add(serp_query)
            await session.commit()
            await session.refresh(serp_query)

            # Process organic search results
            organic_results = results.get("organic_results", [])
            for i, result in enumerate(organic_results, start=1):
                competitor_url = result.get("link")
                if not competitor_url:
                    continue

                # Look up or create CompetitorPage
                stmt = select(CompetitorPage).where(CompetitorPage.url == competitor_url)
                result_competitor = await session.execute(stmt)
                competitor = result_competitor.scalar_one_or_none()
                if not competitor:
                    competitor = CompetitorPage(
                        url=competitor_url,
                        domain=extract_domain(competitor_url),
                        is_active=True,
                        page_metadata={
                            "title": result.get("title", ""),
                            "snippet": result.get("snippet", ""),
                            "position": i
                        }
                    )
                    session.add(competitor)
                    await session.commit()
                    await session.refresh(competitor)

                # Create a SerpEntry
                serp_entry = SerpEntry(
                    serp_query_id=serp_query.id,
                    competitor_page_id=competitor.id,
                    rank=i,
                    url=competitor_url,
                    domain=competitor.domain,
                    snippet=result.get("snippet", "")
                )
                session.add(serp_entry)
            
            await session.commit()
            logger.info(f"SERP search completed for Brief ID: {brief_id}")
            return "SERP search completed"

        except Exception as e:
            logger.error(f"Error in SERP search for Brief ID {brief_id}: {str(e)}")
            return f"SERP search failed: {str(e)}"
