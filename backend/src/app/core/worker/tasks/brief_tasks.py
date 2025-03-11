"""
Module: brief_tasks.py
Contains functions:
  - attach_missing_sections
  - process_all_ai_insights
Moved from functions.py and/or ai_insights_tasks.py.
"""

from typing import Optional, List, Dict, Any
import asyncio
from loguru import logger
from sqlalchemy import select
from arq import Worker
from src.app.core.worker.db import get_db_session
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.core.worker.utils import get_deterministic_job_id, get_tracked_pages
from src.app.models.seo import PerformanceMetrics
from src.app.models.serp import BriefCompetitor
from src.app.models.tracked_page import TrackedPage
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional, Dict, Any, List
import json
import httpx
from bs4 import BeautifulSoup
import re
from src.app.models.enums import LanguageEnum
import uvloop
from arq.worker import Worker, Retry
from arq.connections import RedisSettings, create_pool
from serpapi import GoogleSearch
from sqlalchemy import select, insert, case, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.dialects.postgresql import insert as pg_insert
import numpy as np
from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefSection, Keyword, TrackedPage, PageSnapshot, SnapshotHeading, BriefKeyword, SectionTemplate, Placement
from src.app.models.serp import (
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpQuery,
    SerpEntry,
    BriefCompetitor
)
from firecrawl import FirecrawlApp
from src.app.services.firecrawl import FirecrawlService
from src.app.services.ai_service import AIService, KeywordExtractionRequest, KeywordGenerationRequest, KeywordEmbeddingRequest, ContentAnalysisRequest, KeywordIntentRequest
from src.app.services.serp_service import SerpService, SerpApiRequest, SerpApiKeywordRequest, SerpApiKeywordResponse
from src.app.services.semrush_service import SemrushService, SemrushKeywordRequest, SemrushKeywordResponse, SemrushKeywordDataRequest
from src.app.core.content_analyzer import ContentAnalyzer
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages

async def attach_missing_sections(ctx: Worker, brief_id: int):
    """
    Attach missing section templates to a brief.
    
    Args:
        ctx: ARQ worker context containing Redis connection
        brief_id: The ID of the brief to attach sections to
    """
    logger.info(f"Starting section template attachment for brief [brief_id={brief_id}]")
    
    # Get Redis connection from context
    redis = ctx.get('redis')
    if not redis:
        logger.error(f"Redis connection not found in context [brief_id={brief_id}]")
        return "Error: Redis connection not found"
    
    # Get database session
    async with get_db_session() as db:
        try:
            # Fetch the brief
            brief_query = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
            brief_result = await db.execute(brief_query)
            brief = brief_result.scalar_one_or_none()
            
            if not brief:
                logger.error(f"Brief not found [brief_id={brief_id}]")
                return f"Error: Brief not found [brief_id={brief_id}]"
            
            # Get existing sections for the brief
            sections_query = select(BriefSection).where(
                BriefSection.brief_id == brief_id,
                BriefSection.is_deleted == False
            )
            sections_result = await db.execute(sections_query)
            existing_sections = {section.name: section for section in sections_result.scalars().all()}
            
            # Get templates for brief's language
            template_query = select(SectionTemplate).where(
                SectionTemplate.language == brief.language,
                SectionTemplate.is_deleted == False
            ).order_by(SectionTemplate.section_type)
            templates_result = await db.execute(template_query)
            templates = templates_result.scalars().all()
            
            # Create a map of section_type -> template for easier lookup
            template_map = {t.section_type: t for t in templates}
            
            # Fallback to English templates if needed
            if not templates:
                fallback_query = select(SectionTemplate).where(
                    SectionTemplate.language == LanguageEnum.EN,
                    SectionTemplate.is_deleted == False
                ).order_by(SectionTemplate.section_type)
                fallback_result = await db.execute(fallback_query)
                fallback_templates = fallback_result.scalars().all()
                template_map = {t.section_type: t for t in fallback_templates}
            
            # Get URL from tracked page if available
            url_query = select(TrackedPage).where(
                TrackedPage.brief_id == brief_id,
                TrackedPage.is_deleted == False
            ).limit(1)
            url_result = await db.execute(url_query)
            tracked_page = url_result.scalar_one_or_none()
            page_url = tracked_page.main_url if tracked_page else ""
            page_type = tracked_page.page_type.value if tracked_page and tracked_page.page_type else ""
            
            # Get current ranking if available
            ranking = None
            if hasattr(brief, 'current_rank'):
                ranking = brief.current_rank
            
            # Get required sections from BriefCRUD
            required_sections = ["overview", "keyword_analysis", "competitor_analysis", 
                                "seo_structure", "performance", "content_analysis"]
            
            # Track sections created
            sections_created = []
            now = datetime.now(UTC)
            
            # Create missing sections
            for section_name in required_sections:
                # Skip if section already exists
                if section_name in existing_sections:
                    continue
                
                template = template_map.get(section_name)
                if template:
                    # Process template content to replace placeholders with brief data
                    content = template.default_text
                    if "{{focus_keyword}}" in content:
                        content = content.replace("{{focus_keyword}}", brief.focus_keyword or "")
                    if "{{page_url}}" in content:
                        content = content.replace("{{page_url}}", page_url or "")
                    if "{{page_type}}" in content:
                        content = content.replace("{{page_type}}", page_type or "")
                    if "{{country}}" in content:
                        content = content.replace("{{country}}", brief.country.value if brief.country else "")
                    if "{{language}}" in content:
                        content = content.replace("{{language}}", brief.language.value if brief.language else "")
                    # Do NOT replace {{current_rank}} - keep it as a placeholder for frontend rendering
                    # This allows the ranking to be updated dynamically without changing the section text
                    
                    # Create and save the section
                    section = BriefSection(
                        brief_id=brief.id,
                        name=section_name,
                        content=content,
                        display=True,
                        template_id=template.id,
                        created_at=now,
                        updated_at=now,
                    )
                    db.add(section)
                    sections_created.append(section_name)
                else:
                    # Fallback content if no template is found
                    section = BriefSection(
                        brief_id=brief.id,
                        name=section_name,
                        content=f"# {section_name.title()}\nContent will be available after processing.",
                        display=True,
                        template_id=None,
                        created_at=now,
                        updated_at=now,
                    )
                    db.add(section)
                    sections_created.append(section_name)
            
            # Commit changes
            await db.commit()
            
            if sections_created:
                logger.info(f"Created {len(sections_created)} missing sections for brief [brief_id={brief_id}]: {', '.join(sections_created)}")
                return f"Successfully created {len(sections_created)} missing sections: {', '.join(sections_created)}"
            else:
                logger.info(f"No missing sections to create for brief [brief_id={brief_id}]")
                return "No missing sections to create"
            
        except Exception as e:
            logger.exception(f"Error creating missing sections for brief [brief_id={brief_id}]: {str(e)}")
            await db.rollback()
            return f"Error: {str(e)}"


async def process_all_ai_insights(ctx: Worker, brief_id: int, redis, task_chain: BriefTaskChain, queue_name: str, wait_timeout: int):
    """
    Process all AI insights for a brief.
    
    Args:
        ctx: ARQ worker context
        brief_id: The ID of the brief to process
        redis: Redis connection
        task_chain: BriefTaskChain instance
        queue_name: Queue name to use for jobs
        wait_timeout: Timeout for waiting on job results
    """
    # Import here to avoid circular imports
    from src.app.core.worker.tasks.tracked_page_tasks import process_tracked_page_insights
    from src.app.core.worker.tasks.competitor_tasks import process_competitor_insights
    from src.app.core.worker.tasks.performance_tasks import process_performance_metrics_insights
    
    # Process tracked page insights
    await process_tracked_page_insights(ctx, brief_id, redis, task_chain, queue_name, wait_timeout)
    
    # Process competitor insights
    await process_competitor_insights(ctx, brief_id, redis, task_chain, queue_name, wait_timeout)
    
    # Process performance metrics insights
    await process_performance_metrics_insights(ctx, brief_id, redis, task_chain, queue_name, wait_timeout) 