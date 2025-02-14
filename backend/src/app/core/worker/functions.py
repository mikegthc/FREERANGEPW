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
    Uses the brief's focus_keyword with country (gl) and language (hl) to query SERPAPI.
    
    Country codes (gl):
    - DE: Germany
    - CZ: Czech Republic
    - AU: Australia
    - CH: Switzerland
    - FR: France
    
    Language codes (hl):
    - de: German
    - cs: Czech
    - en: English
    - fr: French
    """
    logger = ctx.get("logger", logging.getLogger(__name__))
    
    async with async_session() as session:
        try:
            # Retrieve the brief using the provided brief_id
            brief = await session.get(Brief, brief_id)
            if not brief:
                error_msg = f"Brief with id {brief_id} not found"
                logger.error(error_msg)
                return error_msg
            
            # Build parameters for SERPAPI call
            params = {
                "q": brief.focus_keyword,
                "gl": brief.country.value.upper(),     # Get enum value and convert to uppercase
                "hl": brief.language.value.lower(),    # Get enum value and convert to lowercase
                "api_key": settings.SERPAPI_KEY,
                "engine": "google",              # Specify the search engine
                "google_domain": f"google.{brief.country.value.lower()}",  # Use country-specific domain
                "num": 100                       # Get maximum results
            }

            logger.info(f"Executing SERPAPI search for brief {brief_id} with keyword: {brief.focus_keyword}")
            logger.info(f"Search params: {params}")

            # Execute the search
            search = GoogleSearch(params)
            results = search.get_dict()

            # Validate SERPAPI response
            if "error" in results:
                error_msg = f"SERPAPI error: {results['error']}"
                logger.error(error_msg)
                return error_msg

            organic_results = results.get("organic_results", [])
            if not organic_results:
                error_msg = f"No organic results found for brief {brief_id}"
                logger.warning(error_msg)
                return error_msg

            logger.info(f"Found {len(organic_results)} organic results for brief {brief_id}")

            # Create a new SerpQuery record
            serp_query = SerpQuery(
                brief_id=brief_id,
                query=brief.focus_keyword,
                location=brief.country.value,  # Store the enum value
                language=brief.language.value,  # Store the enum value
                device="desktop"
            )
            session.add(serp_query)
            await session.commit()
            await session.refresh(serp_query)

            # Process organic search results
            entries_created = 0
            for i, result in enumerate(organic_results, start=1):
                competitor_url = result.get("link")
                if not competitor_url:
                    logger.warning(f"No URL found for result {i}, skipping...")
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
                entries_created += 1
            
            await session.commit()
            success_msg = f"SERP search completed for Brief ID: {brief_id}. Created {entries_created} entries."
            logger.info(success_msg)
            return success_msg

        except Exception as e:
            error_msg = f"Error in SERP search for Brief ID {brief_id}: {str(e)}"
            logger.error(error_msg)
            # Rollback the session in case of error
            await session.rollback()
            return error_msg
