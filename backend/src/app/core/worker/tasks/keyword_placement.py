import asyncio
import logging
from datetime import datetime, UTC
from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.models.seo import (
    Brief, BriefKeyword, SnapshotHeading, PageSnapshot, 
    Placement, TrackedPage, Keyword
)
from src.app.services.ai_service import AIService
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts
from arq.connections import RedisSettings, create_pool
from src.app.core.config import settings
from src.app.core.worker.db import get_db_session
from openai import OpenAI, AsyncOpenAI

logger = logging.getLogger(__name__)

class KeywordPlacementAnalyzer:
    """
    Analyzes and suggests keyword placements for headings in a page.
    """
    
    def __init__(self, use_openai: bool = True):
        """
        Initialize the analyzer.
        
        Args:
            use_openai: Whether to use OpenAI (True) or Dify (False)
        """
        self.use_openai = use_openai
        self.ai_service = AIService()
        
        # Get job-specific timeouts
        _, http_timeout = get_job_timeouts('analyze_and_create_keyword_placements')
        
        self.openai_client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            timeout=http_timeout  # Use the longer timeout
        )
    
    async def analyze_keyword_placements(
        self, 
        keywords: List[Tuple[str, int]], 
        headings: List[Tuple[str, int]]
    ) -> List[Dict[str, Any]]:
        """
        Analyze keyword placements in headlines using AI.
        
        Args:
            keywords: List of tuples (keyword_text, keyword_id)
            headings: List of tuples (heading_text, heading_id)
            
        Returns:
            List of keyword placement suggestions
        """
        # Get job-specific timeouts
        _, http_timeout = get_job_timeouts('analyze_and_create_keyword_placements')
        
        if not self.use_openai:
            # Use Dify if configured
            inputs = {
                "keywords": '\n'.join([f"{kw[0]},{kw[1]}" for kw in keywords]),
                "headings": '\n'.join([f"{hd[0]},{hd[1]}" for hd in headings]),
            }
            response = await self.ai_service.call_dify("get_keyword_placements", inputs)
            content = response
        else:
            # Use OpenAI
            prompt = f"""Assume the role of a SEO expert. Given the list of tuples consisting of keywords and their unique ids, and a list of tuples which represent the structure of a webpage with headlines and their unique ids,
            suggest a distribution of the keyword across different headings. The keywords are ordered by their value for a SEO manager, and the headline hierarchy is represented by their H1 through H6 tag. 
            use the corresponding IDs instead of text for each headline and keyword in the output. 
            Suggest each word at least in one of the headlines. Do not use any keyword twice.
            Do not include any additional text. The order of the headlines must be preserved.
            Each entry must be in a separate line. The headline should be separated from the recommendations by ; The recommendations should be separated by comma. Output the headline id and the trailing ; even if there are no recommendations for it.
            each entry in the output should be structured as follows:
            <headline_id>; <suggestion1_id>, <suggestion2_id>, <suggestion3_id>
            #######################
            This is the headline structure:
            
            {headings}

            #######################
            This is the list of keywords:
            
            {keywords}
            """
            
            try:
                # Use asyncio.wait_for to set a custom timeout for this specific operation
                logger.info(f"Making OpenAI API call with timeout of {http_timeout} seconds")
                chat_completion_task = self.openai_client.chat.completions.create(
                    messages=[{"role": "user", "content": prompt}], 
                    model="gpt-4"
                )
                chat_completion = await asyncio.wait_for(chat_completion_task, timeout=http_timeout)
                content = chat_completion.choices[0].message.content
                logger.info("OpenAI API call completed successfully")
            except asyncio.TimeoutError:
                logger.error(f"OpenAI API call timed out after {http_timeout} seconds")
                raise Exception(f"OpenAI API timeout after {http_timeout} seconds")
            except Exception as e:
                logger.error(f"Error in OpenAI API call: {str(e)}")
                raise

        # Parse the response
        recommendations = content.split("\n")
        result = []
        
        for rec in recommendations:
            if ";" in rec:
                parts = rec.split(";")
                headline_id_str = parts[0].strip()
                
                # Convert headline_id to integer
                try:
                    headline_id = int(headline_id_str)
                except ValueError:
                    logger.warning(f"Invalid headline ID: {headline_id_str}, skipping")
                    continue
                
                # Process suggestions
                suggestions = []
                if len(parts) > 1 and parts[1].strip():
                    for kw_id_str in parts[1].split(","):
                        kw_id_str = kw_id_str.strip()
                        if kw_id_str:
                            try:
                                kw_id = int(kw_id_str)
                                suggestions.append(kw_id)
                            except ValueError:
                                logger.warning(f"Invalid keyword ID: {kw_id_str}, skipping")
                
                result.append({
                    "headline_id": headline_id,
                    "suggestions": suggestions
                })
        
        return result


async def get_keyword_placements(
    brief_id: int,
    db: AsyncSession
) -> List[Dict[str, Any]]:
    """
    Get keyword placement suggestions for a brief.
    
    Args:
        brief_id: ID of the brief
        db: Database session
        
    Returns:
        List of keyword placement suggestions
    """
    # Get brief keywords
    result = await db.execute(
        select(BriefKeyword)
        .where(
            BriefKeyword.brief_id == brief_id,
            BriefKeyword.suggested == True,
            BriefKeyword.is_deleted == False
        )
        .join(Keyword)
        .order_by(Keyword.volume.desc().nullslast())
    )
    brief_keywords = result.scalars().all()
    
    if not brief_keywords:
        logger.warning(f"No keywords found for brief {brief_id}")
        return []
    
    # Get tracked pages
    result = await db.execute(
        select(TrackedPage)
        .where(
            TrackedPage.brief_id == brief_id,
            TrackedPage.is_deleted == False
        )
    )
    tracked_pages = result.scalars().all()
    
    if not tracked_pages:
        logger.warning(f"No tracked pages found for brief {brief_id}")
        return []
    
    # Get the latest snapshot
    result = await db.execute(
        select(PageSnapshot)
        .where(PageSnapshot.tracked_page_id == tracked_pages[0].id)
        .order_by(PageSnapshot.scraped_at.desc())
        .limit(1)
    )
    snapshot = result.scalar_one_or_none()
    
    if not snapshot:
        logger.warning(f"No snapshot found for tracked page {tracked_pages[0].id}")
        return []
    
    # Get headings
    result = await db.execute(
        select(SnapshotHeading)
        .where(SnapshotHeading.snapshot_id == snapshot.id)
        .order_by(SnapshotHeading.position)
    )
    headings = result.scalars().all()
    
    if not headings:
        logger.warning(f"No headings found for snapshot {snapshot.id}")
        return []
    
    # Prepare data for AI analysis
    keyword_data = []
    for kw in brief_keywords:
        keyword = await kw.awaitable_attrs.keyword
        keyword_data.append((keyword.keyword_text, kw.id))
    
    heading_data = []
    for heading in headings:
        heading_data.append((f"h{heading.level}:{heading.text}", heading.id))
    
    # Get AI suggestions
    analyzer = KeywordPlacementAnalyzer()
    suggestions = await analyzer.analyze_keyword_placements(keyword_data, heading_data)
    
    return suggestions


async def create_placements_from_suggestions(
    brief_id: int,
    suggestions: List[Dict[str, Any]],
    db: AsyncSession
) -> int:
    """
    Create placement records from AI suggestions.
    
    Args:
        brief_id: ID of the brief
        suggestions: List of keyword placement suggestions
        db: Database session
        
    Returns:
        Number of placements created
    """
    # Get tracked pages
    result = await db.execute(
        select(TrackedPage)
        .where(
            TrackedPage.brief_id == brief_id,
            TrackedPage.is_deleted == False
        )
    )
    tracked_pages = result.scalars().all()
    
    if not tracked_pages:
        logger.warning(f"No tracked pages found for brief {brief_id}")
        return 0
    
    tracked_page = tracked_pages[0]
    
    # Process each suggestion
    placements_created = 0
    now = datetime.now(UTC)
    
    for suggestion in suggestions:
        heading_id = suggestion["headline_id"]
        
        # Get the heading to verify it exists
        heading = await db.get(SnapshotHeading, heading_id)
        if not heading:
            logger.warning(f"Heading {heading_id} not found, skipping")
            continue
        
        # Process each keyword suggestion for this heading
        for position, keyword_id in enumerate(suggestion["suggestions"]):
            try:
                # Get the brief keyword to verify it exists and get the keyword_id
                brief_keyword = await db.get(BriefKeyword, keyword_id)
                if not brief_keyword:
                    logger.warning(f"Brief keyword {keyword_id} not found, skipping")
                    continue
                
                # Create the placement
                placement = Placement(
                    brief_keyword_id=brief_keyword.id,
                    snapshot_heading_id=heading.id,
                    manual=False,  # AI-suggested
                    tracked_page_id=tracked_page.id,
                    keyword_id=brief_keyword.keyword_id,
                    position=position,
                    date=now
                )
                db.add(placement)
                placements_created += 1
            except Exception as e:
                logger.error(f"Error creating placement for keyword {keyword_id} in heading {heading_id}: {str(e)}")
    
    if placements_created > 0:
        await db.commit()
    
    return placements_created


