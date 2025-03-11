from fastapi import APIRouter, Depends, HTTPException, status, Request, BackgroundTasks
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from urllib.parse import urlparse
from src.app.core.db.database import get_db
from src.app.models.seo import Brief, BriefSection, Placement, SnapshotHeading, BriefKeyword, PerformanceMetrics, SectionTemplate, TrackedPage, PageSnapshot
from src.app.models.tenant_user import TenantUser
from src.app.schemas.seo import (
    BriefCreateAPI, BriefCreateDB, BriefInDB, BriefUpdate,
    BriefOverview, BriefPerformance, BriefKeywordAnalysis,
    BriefCompetitorAnalysis, BriefSEOStructure, BriefContentAnalysis,
    SectionTextUpdate, SectionDisplayUpdate,
    KeywordPlacementCreate, KeywordPlacementResponse,
    SectionHeadingUpdate
)
from src.app.api.dependencies import get_current_user, get_default_tenant, get_arq_redis_connection
from src.app.models.user import User
from src.app.crud.seo import crud_briefs
from loguru import logger
from datetime import datetime, UTC
from src.app.models.tenant import Tenant
from src.app.core.worker.progress import JobProgress
from arq.connections import RedisSettings, create_pool, Redis
from src.app.core.config import settings
from src.app.core.redis_pool import get_arq_redis
import json
from sqlalchemy.orm import selectinload
from bs4 import BeautifulSoup
import random
from src.app.crud.competitor_analysis import get_competitor_analysis, get_snapshot_analysis
from src.app.crud.brief import crud_brief_competitors
from src.app.crud.keyword import brief_keyword as brief_keyword_crud
from src.app.core.worker.task_chain import BriefTaskChain


router = APIRouter(
    tags=["Briefs"]
)

@router.get("", response_model=List[BriefInDB])
async def get_briefs(
    tenant_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant)
):
    """Get all briefs for a tenant."""
    # Use default tenant if no tenant_id is provided
    tenant_id = tenant_id or default_tenant.id
    
    # Build query with joins
    stmt = (
        select(Brief, User.name.label("created_by_name"))
        .outerjoin(User, Brief.created_by_id == User.id)
        .where(Brief.tenant_id == tenant_id, Brief.is_deleted == False)
        .offset(skip)
        .limit(limit)
    )
    
    result = await db.execute(stmt)
    briefs = []
    
    for brief_row, created_by_name in result:
        # Get URL from first tracked page
        tracked_page_url = await brief_row.get_url()
        
        # Create response object with default empty dict for brief_metadata if None
        brief_dict = {
            **brief_row.__dict__,
            "created_by_name": created_by_name,
            "tracked_page_url": tracked_page_url,
            "brief_metadata": brief_row.brief_metadata or {}
        }
        briefs.append(brief_dict)
    
    return briefs

@router.post("", response_model=BriefInDB, status_code=status.HTTP_201_CREATED)
async def create_brief(
    brief: BriefCreateAPI,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new brief."""
    try:
        # Get the first tenant from user's tenant_users
        stmt = select(TenantUser).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted == False
        ).limit(1)
        result = await db.execute(stmt)
        tenant_user = result.scalar_one_or_none()
        
        if not tenant_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is not associated with any tenant"
            )
        
        # Get the data without tenant_id
        brief_data = brief.model_dump(exclude={'tenant_id'})
        
        # Create internal brief object with required fields
        brief_db = BriefCreateDB(
            **brief_data,
            created_by_id=current_user.id,
            tenant_id=tenant_user.tenant_id  # Use the first tenant's ID
        )
        
        # Create the brief
        db_brief = await crud_briefs.create(db, obj_in=brief_db)
        return db_brief
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@router.get("/{brief_id}", response_model=BriefInDB)
async def get_brief(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get a specific brief by ID."""
    result = await db.execute(
        select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    )
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief

@router.put("/{brief_id}", response_model=BriefInDB)
async def update_brief(brief_id: int, brief: BriefUpdate, db: AsyncSession = Depends(get_db)):
    """Update a specific brief."""
    result = await db.execute(
        select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    )
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    try:
        updated_brief = await crud_briefs.update(db, db_obj=db_brief, obj_in=brief)
        return updated_brief
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

@router.delete("/{brief_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brief(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Soft delete a brief."""
    result = await db.execute(
        select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    )
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    db_brief.is_deleted = True
    await db.commit()
    return

@router.post("/{brief_id}/process", response_model=BriefInDB)
async def process_brief(
    brief_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Process a brief by triggering the content analysis pipeline:
    1. SERP Analysis - Find competitor pages
    2. Content Scraping - Get competitor content
    3. Content Analysis - Analyze competitor content
    4. Keyword Analysis - Extract and analyze keywords
    5. SEO Recommendations - Generate optimization suggestions
    
    Args:
        brief_id: ID of the Brief to process
        request: FastAPI request object
        background_tasks: FastAPI background tasks
        db: Database session
        current_user: Current authenticated user

    Returns:
        BriefInDB with status message

    Raises:
        HTTPException: If brief not found or user doesn't have permission
    """
    try:
        # Verify brief exists and user has access
        stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
        result = await db.execute(stmt)
        brief = result.scalar_one_or_none()
        
        if not brief:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Brief {brief_id} not found"
            )
        
        # Check if user has access to this brief
        if not current_user.is_superuser and brief.tenant_id != current_user.default_tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions to process this brief"
            )

        # Set processing status and started_at timestamp
        brief.status = "processing"
        brief.started_at = datetime.now(UTC)
        brief.completed_at = None  # Reset completed_at in case of reprocessing
        await db.commit()
        await db.refresh(brief)

        # Start the processing pipeline
        job = await request.app.state.arq_redis.enqueue_job(
            "process_brief",
            brief_id,
            _queue_name='arq:queue',
            _job_id=f"brief_process_{brief_id}_{int(brief.started_at.timestamp())}"
        )

        return brief

    except Exception as e:
        logger.error(f"Error processing brief {brief_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing brief: {str(e)}"
        )

@router.get("/{brief_id}/overview", response_model=BriefOverview)
async def get_brief_overview(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get overview section of a brief."""
    # Query brief with tracked_pages relationship loaded
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False).options(
        selectinload(Brief.tracked_pages)
    )
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Get section data
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == "overview"
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    # Get the latest performance metrics for the brief's tracked pages
    ranking = 0
    tracked_page = None
    page_url = ""
    page_type = ""
    
    if brief.tracked_pages:
        # Get the first tracked page (assuming one brief is associated with one primary page)
        tracked_page = brief.tracked_pages[0] if brief.tracked_pages else None
        tracked_page_id = tracked_page.id if tracked_page else None
        
        # Get the URL from tracked page
        if tracked_page:
            page_url = tracked_page.main_url
            page_type = tracked_page.page_type.value if tracked_page.page_type else ""
        
        if tracked_page_id:
            # Query for the latest performance metrics
            stmt = select(PerformanceMetrics).where(
                PerformanceMetrics.tracked_page_id == tracked_page_id
            ).order_by(PerformanceMetrics.date.desc()).limit(1)
            
            result = await db.execute(stmt)
            latest_metrics = result.scalar_one_or_none()
            
            if latest_metrics:
                ranking = int(latest_metrics.position)  # Convert position to ranking
    
    # If no URL from tracked page, try to get it from brief metadata
    if not page_url and brief.brief_metadata and "url" in brief.brief_metadata:
        page_url = brief.brief_metadata.get("url", "")
    
    # If no page type from tracked page, try to get it from brief metadata
    if not page_type and brief.brief_metadata and "page_type" in brief.brief_metadata:
        page_type = brief.brief_metadata.get("page_type", "")
    
    # If no section exists, create one with default text from template
    if not section:
        # Get template for brief's language
        template_query = select(SectionTemplate).where(
            SectionTemplate.language == brief.language,
            SectionTemplate.section_type == "overview",
            SectionTemplate.is_deleted == False
        )
        template_result = await db.execute(template_query)
        template = template_result.scalar_one_or_none()
        
        # Process template content or use fallback
        if template:
            content = template.default_text
            # Replace placeholders with brief data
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
            if "{{current_rank}}" in content:
                # Check if we have tracked_page_rank in brief_metadata
                tracked_page_rank = None
                if brief.brief_metadata and "tracked_page_rank" in brief.brief_metadata:
                    tracked_page_rank = brief.brief_metadata["tracked_page_rank"]
                
                # Use tracked_page_rank if available, otherwise use ranking or default to "N/A"
                rank_value = tracked_page_rank if tracked_page_rank is not None else (ranking or "N/A")
                content = content.replace("{{current_rank}}", str(rank_value))
        else:
            # fail by returning no template found error
            raise HTTPException(status_code=404, detail="No template found for this language")

        # Create and save the section
        section = BriefSection(
            brief_id=brief_id,
            name="overview",
            content=content,
            display=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            template_id=template.id if template else None
        )
        db.add(section)
        await db.commit()
        await db.refresh(section)
    else:
        # Update existing section with current data
        content = section.content
        
        # Replace placeholders with brief data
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
        if "{{current_rank}}" in content:
            # Check if we have tracked_page_rank in brief_metadata
            tracked_page_rank = None
            if brief.brief_metadata and "tracked_page_rank" in brief.brief_metadata:
                tracked_page_rank = brief.brief_metadata["tracked_page_rank"]
            
            # Use tracked_page_rank if available, otherwise use ranking or default to "N/A"
            rank_value = tracked_page_rank if tracked_page_rank is not None else (ranking or "N/A")
            content = content.replace("{{current_rank}}", str(rank_value))
        
        # Only update if content has changed
        if content != section.content:
            section.content = content
            section.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(section)
    
    return BriefOverview(
        section_text=section.content,
        display=section.display,
        title=brief.title,
        description=brief.description,
        status=brief.status,
        priority=brief.priority,
        focus_keyword=brief.focus_keyword,
        country=brief.country,
        language=brief.language,
        ranking=ranking,
        url=page_url,
        brief_metadata=brief.brief_metadata or {}
    )

@router.get("/{brief_id}/performance", response_model=BriefPerformance)
async def get_brief_performance(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get performance metrics of a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Get section data
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == "performance"
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    # Get tracked page for this brief
    tracked_page_result = await db.execute(
        select(TrackedPage)
        .where(TrackedPage.brief_id == brief_id)
        .where(TrackedPage.is_deleted == False)  # noqa: E712
        .limit(1)
    )
    tracked_page = tracked_page_result.scalar_one_or_none()
    
    # Default response with empty metrics
    performance_data = {
        "section_text": section.content if section else "Performance metrics will be available after processing",
        "display": section.display if section else True,
        "metrics": [],
        "insights": "Performance insights will be available after processing",
        "ai_insights": None
    }
    
    # If we have a tracked page, try to get performance metrics
    if tracked_page:
        # Get performance metrics for this tracked page
        performance_result = await db.execute(
            select(PerformanceMetrics)
            .where(PerformanceMetrics.tracked_page_id == tracked_page.id)
            .order_by(PerformanceMetrics.id.desc())
            .limit(1)
        )
        performance = performance_result.scalar_one_or_none()
        
        # If we have performance data, update the response
        if performance:
            try:
                metrics_data = json.loads(performance.metrics)
                performance_data["metrics"] = metrics_data
                performance_data["insights"] = performance.insights or "No insights available."
                
                # Treat ai_insights as a simple string field
                if performance.ai_insights:
                    # Check if it's using the legacy format
                    if performance.ai_insights.get('legacy_format'):
                        performance_data["ai_insights"] = performance.ai_insights.get('summary', '')
                    # Check if it has a summary field that's a string
                    elif isinstance(performance.ai_insights.get('summary'), str):
                        performance_data["ai_insights"] = performance.ai_insights['summary']
                    # Check if it has a summary field that's a list
                    elif isinstance(performance.ai_insights.get('summary'), list):
                        performance_data["ai_insights"] = "\n\n".join(performance.ai_insights['summary'])
                    # Fallback to string representation of the whole object
                    else:
                        try:
                            performance_data["ai_insights"] = str(performance.ai_insights)
                        except:
                            performance_data["ai_insights"] = None
                else:
                    performance_data["ai_insights"] = None
            except (json.JSONDecodeError, TypeError):
                logger.warning(f"Failed to parse performance metrics for brief {brief_id}")
    
    return BriefPerformance(**performance_data)

@router.get("/{brief_id}/keyword_analysis", response_model=BriefKeywordAnalysis)
async def get_brief_keyword_analysis(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get keyword analysis data of a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    if not brief.brief_metadata:
        raise HTTPException(status_code=404, detail="Brief metadata not found")
    domestic_rank = brief.brief_metadata.get("tracked_page_rank", None)
    if domestic_rank == 1:
        return BriefKeywordAnalysis(
        section_text="Tracked Page is ranked #1, No Keyword Suggestion Generated",
        display=False,
        keyword_number_1=True,
        keyword_suggestions={
            "competitors": [],
            "data": []
        },
        keyword_placement_suggestions=[]
    )

    domestic_url = brief.brief_metadata["tracked_page_url"] if "tracked_page_url" in brief.brief_metadata else None
    
    try:
        domestic_name = urlparse(domestic_url).netloc
    except:
        domestic_name = "Allianz"
    # Get section data
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == "keyword_analysis"
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    # Get tracked pages
    tracked_pages = await brief.awaitable_attrs.tracked_pages
    if not tracked_pages:
        return BriefKeywordAnalysis(
            section_text=section.content if section else f"Keyword analysis for '{brief.focus_keyword}'",
            display=section.display if section else True,
            keyword_number_1=False,
            keyword_suggestions={
                "competitors": [],
                "data": []
            },
            keyword_placement_suggestions=[]
        )
    
    # Get the first tracked page
    tracked_page = tracked_pages[0]
    
    # Get the latest snapshot
    stmt = select(PageSnapshot).where(
        PageSnapshot.tracked_page_id == tracked_page.id
    ).order_by(PageSnapshot.scraped_at.desc()).limit(1)
    result = await db.execute(stmt)
    snapshot = result.scalar_one_or_none()
    
    # Get keyword placement suggestions
    keyword_placement_suggestions = []
    
    if snapshot:
        # Get all placements for the brief
        stmt = select(Placement).join(
            SnapshotHeading, Placement.snapshot_heading_id == SnapshotHeading.id
        ).join(
            PageSnapshot, SnapshotHeading.snapshot_id == PageSnapshot.id
        ).where(
            PageSnapshot.tracked_page_id == tracked_page.id
        ).order_by(SnapshotHeading.position, Placement.position)
        result = await db.execute(stmt)
        all_placements = result.scalars().all()
        
        # Group by heading
        grouped_placements = {}
        for placement in all_placements:
            heading = await placement.awaitable_attrs.heading
            brief_keyword = await placement.awaitable_attrs.brief_keyword
            keyword = await brief_keyword.awaitable_attrs.keyword
            
            if heading.id not in grouped_placements:
                grouped_placements[heading.id] = {
                    "heading_id": heading.id,
                    "text": heading.text,
                    "type": f"h{heading.level}",
                    "suggestions": []
                }
            
            grouped_placements[heading.id]["suggestions"].append({
                "suggestion": keyword.keyword_text,
                "number": keyword.volume or 0,
                "keyword_id": brief_keyword.id,
                "manual": placement.manual,
                "placement_id": placement.id
            })
        
        keyword_placement_suggestions = list(grouped_placements.values())
    
    brief_keywords = await brief_keyword_crud.get_by_brief_for_frontend(
        db,
        brief_id=brief_id,
        skip=0,
        limit=None
    )
    if not brief_keywords:
        logger.warning(f"No brief keywords found for brief {brief_id}")
    competitors = await crud_brief_competitors.get_primary_competitors(db, brief_id=brief_id)
    if not competitors:
        logger.warning(f"No competitors found for brief {brief_id}")
    
    competitors_dicts = [{
        "position": c.competitor_page.page_metadata.get("position"),
        "name": c.competitor_page.domain,
        "url": c.competitor_page.url,
        "domestic": False
        }
        for c in competitors]
    competitors_dicts = sorted(competitors_dicts, key=lambda c: c["position"])


    domestic_is_in_competitors = False
    for competitor in competitors_dicts:
        if domestic_name.lower() in competitor["url"].lower():
            competitor["domestic"] = True
            domestic_is_in_competitors = True
            break
    if not domestic_is_in_competitors: 
        competitors_dicts.append({
            "position": domestic_rank,
            "name": domestic_name,
            "url": domestic_url,
            "domestic": True
        })
    return BriefKeywordAnalysis(
        section_text=section.content if section else f"Keyword analysis for '{brief.focus_keyword}'",
        display=section.display if section else True,
        keyword_number_1=False,
        keyword_suggestions={
            "competitors": competitors_dicts,
            "data": brief_keywords
        },
        keyword_placement_suggestions=keyword_placement_suggestions
    )

@router.get("/{brief_id}/competitor_analysis", response_model=BriefCompetitorAnalysis)
async def get_brief_competitor_analysis(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get competitor analysis data of a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Use the new service function to get competitor analysis data
    competitor_analysis = await get_competitor_analysis(brief_id, db)
    domestic_analysis = await get_snapshot_analysis(brief_id, db)
    domestic_rank = domestic_analysis.get("number", 6)
    if domestic_rank == 1:
        return BriefCompetitorAnalysis(
            section_text=competitor_analysis.section_text,
            display=competitor_analysis.display,
            competitors=[domestic_analysis],
            average_word_count=None,
            common_topics=[],
            domestic_is_first=True
        )
    # logger.debug(domestic_analysis)
    # Convert Competitor objects to dictionaries
    competitors_dict = []
    for competitor in competitor_analysis.competitors[:domestic_rank-1]:
        # Use model_dump() to convert Pydantic model to dict
        if hasattr(competitor, 'model_dump'):
            competitors_dict.append(competitor.model_dump())
        # Fallback for older Pydantic versions or if it's already a dict
        elif hasattr(competitor, 'dict'):
            competitors_dict.append(competitor.dict())
        else:
            # If it's already a dict or has a __dict__ attribute
            competitors_dict.append(dict(competitor))
    
    # Convert from CompetitorAnalysisResponse to BriefCompetitorAnalysis
    return BriefCompetitorAnalysis(
        section_text=competitor_analysis.section_text,
        display=competitor_analysis.display,
        competitors=competitors_dict + [domestic_analysis],
        average_word_count=None,  # Not implemented yet
        common_topics=[]  # Not implemented yet
    )

@router.get("/{brief_id}/seo_structure", response_model=BriefSEOStructure)
async def get_brief_seo_structure(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get SEO structure recommendations of a brief."""
    # Get the brief
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Get section data
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == "seo_structure"
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    # Get the tracked page associated with this brief
    stmt = select(TrackedPage).where(
        TrackedPage.brief_id == brief_id,
        TrackedPage.is_deleted == False
    )
    result = await db.execute(stmt)
    tracked_page = result.scalar_one_or_none()
    
    if not tracked_page:
        # Return default empty structure if no tracked page
        return BriefSEOStructure(
            section_text=section.content if section else "SEO structure recommendations will be available after processing",
            display=section.display if section else True,
            headlines=[],
            social={
                "og_title": "",
                "og_description": "",
                "og_type": "",
                "og_image": "",
                "og_url": "",
                "og_site_name": ""
            },
            indexability={
                "canonical_url": "",
                "robots_txt": "",
                "robots_meta_tag": "",
                "x_robots_tag": "",
                "sitemaps": []
            },
            meta={
                "title": "",
                "description": ""
            },
            cta=0,
            images=[],
            infographics=[],
            external_links=[],
            internal_links=[],
            links=[]
        )
    
    # Get the latest page snapshot
    stmt = select(PageSnapshot).where(
        PageSnapshot.tracked_page_id == tracked_page.id
    ).order_by(PageSnapshot.scraped_at.desc()).limit(1)
    result = await db.execute(stmt)
    snapshot = result.scalar_one_or_none()
    
    if not snapshot or not snapshot.content_analysis:
        # Return default empty structure if no snapshot or content analysis
        return BriefSEOStructure(
            section_text=section.content if section else "SEO structure recommendations will be available after processing",
            display=section.display if section else True,
            headlines=[],
            social={
                "og_title": "",
                "og_description": "",
                "og_type": "",
                "og_image": "",
                "og_url": "",
                "og_site_name": ""
            },
            indexability={
                "canonical_url": "",
                "robots_txt": "",
                "robots_meta_tag": "",
                "x_robots_tag": "",
                "sitemaps": []
            },
            meta={
                "title": "",
                "description": ""
            },
            cta=0,
            images=[],
            infographics=[],
            external_links=[],
            internal_links=[],
            links=[]
        )
    
    # Get headings from the snapshot
    stmt = select(SnapshotHeading).where(
        SnapshotHeading.snapshot_id == snapshot.id
    ).order_by(SnapshotHeading.position)
    result = await db.execute(stmt)
    headings = result.scalars().all()
    
    # Format headings according to the expected schema
    formatted_headlines = []
    for heading in headings:
        formatted_headlines.append({
            "type": f"h{heading.level}",
            "text": heading.text
        })
    
    # Extract SEO data from content_analysis
    content_analysis = snapshot.content_analysis or {}
    seo_metrics = content_analysis.get("seo_metrics", {})
    content_elements = content_analysis.get("content_elements", {})
    structured_data = content_analysis.get("structured_data", {})
    visual_elements = content_analysis.get("visual_elements", {})
    # Extract social/OG data
    social_data = {
        "og_title": "",
        "og_description": "",
        "og_type": "",
        "og_image": "",
        "og_url": "",
        "og_site_name": ""
    }
    
    # Extract OpenGraph data from content_analysis
    if "structured_data" in content_analysis and "by_type" in content_analysis["structured_data"]:
        structured_data = content_analysis["structured_data"]
        
        # Check if opengraph data exists in by_type
        if "opengraph" in structured_data["by_type"]:
            og_data = structured_data["by_type"]["opengraph"]
            
            # Map OpenGraph properties to our response format
            if isinstance(og_data, dict):
                # Direct mapping of properties
                social_data["og_title"] = og_data.get("og:title", "")
                social_data["og_description"] = og_data.get("og:description", "")
                social_data["og_type"] = og_data.get("og:type", "")
                social_data["og_image"] = og_data.get("og:image", "")
                social_data["og_url"] = og_data.get("og:url", "")
                social_data["og_site_name"] = og_data.get("og:site_name", "")
    
    # Fallback: If no OpenGraph data found in content_analysis, try to extract directly from HTML
    if not any(social_data.values()):
        # Parse HTML with BeautifulSoup
        soup = BeautifulSoup(snapshot.raw_html, 'html.parser')
        
        # Find all meta tags with property attributes (OpenGraph uses these)
        og_tags = soup.find_all('meta', property=lambda x: x and x.startswith('og:'))
        
        for tag in og_tags:
            prop = tag.get('property', '')
            content = tag.get('content', '')
            
            if prop == 'og:title':
                social_data["og_title"] = content
            elif prop == 'og:description':
                social_data["og_description"] = content
            elif prop == 'og:type':
                social_data["og_type"] = content
            elif prop == 'og:image':
                social_data["og_image"] = content
            elif prop == 'og:url':
                social_data["og_url"] = content
            elif prop == 'og:site_name':
                social_data["og_site_name"] = content
    
    # Ensure social data values are strings, not None
    for key in social_data:
        if social_data[key] is None:
            social_data[key] = ""
    
    # Extract meta data
    meta_tags = seo_metrics.get("meta_tags", {})
    meta_data = {
        "title": meta_tags.get("title", ""),
        "description": meta_tags.get("description", "")
    }
    
    # Ensure meta values are strings, not None
    if meta_data["title"] is None:
        meta_data["title"] = ""
    if meta_data["description"] is None:
        meta_data["description"] = ""
    
    # Extract indexability data
    indexability_data = {
        "canonical_url": meta_tags.get("canonical", ""),
        "robots_txt": "",  # This might need to be extracted from another location
        "robots_meta_tag": meta_tags.get("robots", "") or "",
        "x_robots_tag": "",  # This might need to be extracted from HTTP headers
        "sitemaps": []  # This might need to be extracted from another location
    }
    
    # Ensure indexability values are strings, not None
    if indexability_data["canonical_url"] is None:
        indexability_data["canonical_url"] = ""
    if indexability_data["robots_meta_tag"] is None:
        indexability_data["robots_meta_tag"] = ""
    
    # Extract images data
    images_data = []
    image_details = content_elements.get("images", {}).get("details", [])
    if image_details:
        for img in image_details:
            images_data.append({
                "alt": img.get("alt", "") or "",
                "title": img.get("title", "") or "",
                "url": img.get("src", "") or ""
            })
    elif visual_elements.get("images", {}):
        without_alt = visual_elements.get("images", {}).get("count", 0) - visual_elements.get("images", {}).get("with_alt", 0)
        images_data = [
            {"alt": "", "title": "placeholder", "url": ""}
        ] * without_alt
        images_data.extend([
            {"alt": "placeholder",
            "title": "placeholder",
            "url": ""}
        ] * visual_elements.get("images", {}).get("with_alt", 0))

    
    # Extract links data
    internal_links = []
    external_links = []
    
    if content_elements.get("links", {}):
        for link in content_elements.get("links", {}).get("internal_links", []):
            internal_links.append({
                "text": link.get("text", "") or "",
                "url": link.get("href", "") or "",
                "type": link.get("type", "text") or "text"
            })
        
        for link in content_elements.get("links", {}).get("external_links", []):
            external_links.append({
                "text": link.get("text", "") or "",
                "url": link.get("href", "") or "",
                "type": link.get("type", "text") or "text"
            })

    elif visual_elements.get("links", {}):
        for link in visual_elements.get("links", {}).get("internal_links", []):
            internal_links.append({
                "text": link.get("text", "") or "",
                "url": link.get("href", "") or "",
                "type": link.get("type", "text") or "text"
            })
        
        for link in visual_elements.get("links", {}).get("external_links", []):
            external_links.append({
                "text": link.get("text", "") or "",
                "url": link.get("href", "") or "",
                "type": link.get("type", "text") or "text"
            })
    
    # Combine all links for the "links" field
    all_links = internal_links + external_links
    
    # Get CTA count
    cta_count = content_elements.get("ctas", {}).get("count", 0)
    
    # Build and return the complete response
    return BriefSEOStructure(
        section_text=section.content if section else "SEO structure analysis of the page",
        display=section.display if section else True,
        headlines=formatted_headlines,
        social=social_data,
        indexability=indexability_data,
        meta=meta_data,
        cta=cta_count,
        images=images_data,
        infographics=[],  # We might need to identify these separately
        external_links=external_links,
        internal_links=internal_links,
        links=all_links
    )

@router.get("/{brief_id}/content_analysis", response_model=BriefContentAnalysis)
async def get_brief_content_analysis(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get content analysis data of a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Get section data
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == "content_analysis"
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    return BriefContentAnalysis(
        section_text=section.content if section else "Content analysis will be available after processing",
        display=section.display if section else True,
        readability_score=None,
        content_gaps=[],
        improvement_suggestions=[],
        word_count=None
    )

@router.put("/{brief_id}/section_text", response_model=dict)
async def update_section_text(
    brief_id: int,
    update: SectionTextUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update section text for a brief."""
    # Verify brief exists
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Validate text is not empty
    if not update.text.strip():
        raise HTTPException(
            status_code=422,
            detail="Section text cannot be empty"
        )
    
    # Get or create section
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == update.section
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    if not section:
        section = BriefSection(
            brief_id=brief_id,
            name=update.section,
            content=update.text,
            display=True
        )
        db.add(section)
    else:
        section.content = update.text
    
    await db.commit()
    
    return {"status": "success", "message": "Section text updated"}

@router.put("/{brief_id}/section_display", response_model=dict)
async def update_section_display(
    brief_id: int,
    update: SectionDisplayUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update section display status for a brief."""
    # Verify brief exists
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Get or create section
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == update.section
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    if not section:
        section = BriefSection(
            brief_id=brief_id,
            name=update.section,
            content="",
            display=update.status
        )
        db.add(section)
    else:
        section.display = update.status
    
    await db.commit()
    
    return {"status": "success", "message": "Section display status updated"}

@router.put("/{brief_id}/section_heading", response_model=dict)
async def update_section_heading(
    brief_id: int,
    update: SectionHeadingUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update section heading for a brief."""
    # Verify brief exists
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Validate heading is not empty
    if not update.heading.strip():
        raise HTTPException(
            status_code=422,
            detail="Section heading cannot be empty"
        )
    
    # Get or create section
    stmt = select(BriefSection).where(
        BriefSection.brief_id == brief_id,
        BriefSection.name == update.section
    )
    result = await db.execute(stmt)
    section = result.scalar_one_or_none()
    
    if not section:
        # If section doesn't exist, create a new one with the heading
        # Get template for brief's language
        template_query = select(SectionTemplate).where(
            SectionTemplate.language == brief.language,
            SectionTemplate.section_type == update.section,
            SectionTemplate.is_deleted == False
        )
        template_result = await db.execute(template_query)
        template = template_result.scalar_one_or_none()
        
        content = template.default_text if template else ""
        
        section = BriefSection(
            brief_id=brief_id,
            name=update.section,
            content=content,
            display=True,
            heading=update.heading,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            template_id=template.id if template else None
        )
        db.add(section)
    else:
        # Update existing section heading
        section.heading = update.heading
        section.updated_at = datetime.now(UTC)
    
    await db.commit()
    
    return {"status": "success", "message": "Section heading updated"}

@router.post("/{brief_id}/keyword_placements", response_model=KeywordPlacementResponse)
async def create_keyword_placement(
    brief_id: int,
    placement: KeywordPlacementCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new keyword placement."""
    # Verify brief exists
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Verify heading exists
    stmt = select(SnapshotHeading).where(SnapshotHeading.id == placement.heading_id)
    result = await db.execute(stmt)
    heading = result.scalar_one_or_none()
    if not heading:
        raise HTTPException(status_code=404, detail="Heading not found")
    
    # Verify keyword exists
    stmt = select(BriefKeyword).where(BriefKeyword.id == placement.keyword_data_id)
    result = await db.execute(stmt)
    keyword = result.scalar_one_or_none()
    if not keyword:
        raise HTTPException(status_code=404, detail="Keyword not found")
    
    # Create placement
    tracked_pages = await brief.awaitable_attrs.tracked_pages
    if not tracked_pages:
        raise HTTPException(status_code=400, detail="Brief has no tracked pages")
    
    new_placement = Placement(
        brief_keyword_id=keyword.id,
        snapshot_heading_id=heading.id,
        manual=placement.manual,
        tracked_page_id=tracked_pages[0].id,  # Use first tracked page
        keyword_id=keyword.keyword_id,
        position=heading.position,
        date=datetime.now(UTC)
    )
    
    db.add(new_placement)
    await db.commit()
    await db.refresh(new_placement)
    
    return KeywordPlacementResponse(
        placement_id=new_placement.id,
        heading_id=new_placement.snapshot_heading_id,
        keyword_data_id=new_placement.brief_keyword_id,
        manual=new_placement.manual,
        position=new_placement.position,
        date=new_placement.date
    )

@router.delete("/keyword_placements/{placement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_keyword_placement(
    placement_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a keyword placement."""
    # Verify placement exists
    stmt = select(Placement).where(Placement.id == placement_id)
    result = await db.execute(stmt)
    placement = result.scalar_one_or_none()
    if not placement:
        raise HTTPException(status_code=404, detail="Placement not found")
    
    # Delete placement
    await db.delete(placement)
    await db.commit()
    
    return None

@router.post("/{brief_id}/recalculate_placements", response_model=Dict[str, Any])
async def recalculate_placements(
    brief_id: int,
    force: bool = True,  # Default to True to force recalculation
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    arq_redis: Redis = Depends(get_arq_redis_connection)
):
    """
    Trigger recalculation of AI keyword placement suggestions.
    This will enqueue an ARQ task to analyze and create keyword placements.
    If force=True, it will recalculate even if placements already exist.
    """
    # Verify brief exists
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Check if brief has keywords
    stmt = select(BriefKeyword).where(
        BriefKeyword.brief_id == brief_id,
        BriefKeyword.is_deleted == False
    )
    result = await db.execute(stmt)
    keywords = result.scalars().all()
    if not keywords:
        raise HTTPException(status_code=400, detail="Brief has no keywords")
    
    # Check if brief has tracked pages
    tracked_pages = await brief.awaitable_attrs.tracked_pages
    if not tracked_pages:
        raise HTTPException(status_code=400, detail="Brief has no tracked pages")
    
    # Enqueue ARQ task
    job = await arq_redis.enqueue_job(
        "analyze_and_create_keyword_placements",
        brief_id,
        force,  # Pass the force parameter to the task
        _job_id=f"keyword_placements_{brief_id}_{datetime.now(UTC).timestamp()}"
    )
    
    return {
        "status": "success",
        "message": "Keyword placement analysis triggered",
        "job_id": job.job_id
    }

@router.get("/{brief_id}/processing-status", response_model=Dict[str, Any])
async def get_brief_processing_status(
    brief_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get detailed processing status for a brief.
    
    Returns status information for each step in the processing pipeline
    with percentage completion and current operation details.
    """
    try:
        # Verify brief exists and user has access
        stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
        result = await db.execute(stmt)
        brief = result.scalar_one_or_none()
        
        if not brief:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Brief {brief_id} not found"
            )
        
        # Check if user has access to this brief
        if not current_user.is_superuser and brief.tenant_id != current_user.default_tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions to access this brief"
            )
        
        # Get Redis connection from app state
        redis = request.app.state.arq_redis
        
        # Create task chain instance to access Redis data
        task_chain = BriefTaskChain(brief_id)
        task_chain_data = await task_chain.get_task_chain(redis)
        
        # Extract detailed status information
        tasks = task_chain_data.get("tasks", {})
        errors = task_chain_data.get("errors", [])
        steps = task_chain_data.get("steps", {})
        current_task = task_chain_data.get("current_task")
        
        # Calculate overall progress
        completed_tasks = sum(1 for status in tasks.values() if status)
        total_tasks = len(tasks) if tasks else 0
        overall_progress = (completed_tasks / total_tasks) * 100 if total_tasks > 0 else 0
        
        # Get the active steps for the current task
        active_steps = {}
        if current_task:
            active_steps = {
                step_id: step_data for step_id, step_data in steps.items() 
                if step_id.startswith(f"{current_task}_") and step_data["status"] == "in_progress"
            }
        
        # Get job ID from brief metadata or construct it
        job_id = None
        if brief.started_at:
            job_id = f"brief_process_{brief_id}_{int(brief.started_at.timestamp())}"
        
        # Check for active ARQ job
        job_exists = False
        if job_id:
            job_key = f"arq:job:{job_id}"
            job_exists = await redis.exists(job_key)
        
        # Determine overall status
        all_tasks_complete = completed_tasks == total_tasks
        has_errors = len(errors) > 0
        
        if brief.status == "completed" or (all_tasks_complete and not job_exists):
            status_value = "completed"
            message = "Brief processing completed"
            current_task = None  # Clear current task when complete
        elif brief.status == "failed":
            status_value = "failed"
            message = brief.brief_metadata.get("error_message", "Brief processing failed")
        elif job_exists and brief.status == "processing":
            if current_task and not tasks.get(current_task, False):
                status_value = "processing"
                message = f"Processing brief: {current_task}"
            else:
                # If current task is complete or invalid, look for the first incomplete task
                incomplete_task = next((task for task, status in tasks.items() if not status), None)
                current_task = incomplete_task
                status_value = "processing"
                message = f"Processing brief: {incomplete_task or 'finalizing'}"
        else:
            status_value = "not_started" if not brief.started_at else "unknown"
            message = "Brief processing has not started" if status_value == "not_started" else "Status unknown"
            
        # If all tasks are complete but job is still active, show as finalizing
        if all_tasks_complete and job_exists and brief.status == "processing":
            message = "Processing brief: finalizing"
        
        # Build the detailed response
        return {
            "brief_id": brief_id,  # Add brief_id to the response
            "status": status_value,
            "message": message,
            "progress": min(100, round(overall_progress, 1)),
            "current_task": current_task,
            "started_at": brief.started_at.isoformat() if brief.started_at else None,
            "completed_at": brief.completed_at.isoformat() if brief.completed_at else None,
            "tasks": {
                task: {
                    "completed": status, 
                    "has_errors": any(e["task"] == task for e in errors)
                }
                for task, status in tasks.items()
            },
            "active_steps": active_steps,
            "errors": errors,
            "is_job_active": bool(job_exists)  # Convert to boolean
        }

    except Exception as e:
        logger.error(f"Error getting brief processing status: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting processing status: {str(e)}"
        )

@router.post("/{brief_id}/attach_missing_sections", response_model=dict)
async def attach_sections_to_brief(
    brief_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Attach missing section templates to a brief.
    This will add any required sections that don't already exist but won't modify existing sections.
    """
    # Verify brief exists
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    # Queue the background task to attach missing sections
    try:
        redis = request.app.state.arq_redis
        if not redis:
            raise HTTPException(
                status_code=500,
                detail="Background task service unavailable"
            )
        
        # Create a deterministic job ID to prevent duplicate jobs
        job_id = f"attach_sections:{brief_id}:{datetime.now(UTC).strftime('%Y%m%d%H%M')}"
        
        # Enqueue job without tracking
        job = await redis.enqueue_job(
            'attach_missing_sections',
            brief_id,
            _job_id=job_id
        )
        
        if not job:
            return {
                "status": "already_processing",
                "message": "A similar job is already in progress or completed recently"
            }
        
        return {
            "status": "success",
            "message": "Background task started to attach missing sections"
        }
        
    except Exception as e:
        logger.exception(f"Error enqueuing task to attach sections: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to start background task: {str(e)}"
        )

@router.post("/{brief_id}/refresh_performance", response_model=Dict[str, Any])
async def refresh_brief_performance(
    brief_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Refresh performance data for a brief.
    
    This endpoint triggers a background task to fetch fresh performance data
    from Google Search Console for a specific brief.
    """
    # Check if brief exists
    brief = await db.get(Brief, brief_id)
    if not brief:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Brief with ID {brief_id} not found"
        )
    
    # Create Redis connection
    redis_settings = RedisSettings(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        password=settings.REDIS_PASSWORD,
        database=settings.REDIS_DB
    )
    redis = await create_pool(redis_settings)
    
    # Enqueue the task to refresh performance data
    job = await redis.enqueue_job(
        'fetch_page_performance',
        brief_id,
        True,  # Force refresh
        _job_id=f"fetch_page_performance_{brief_id}"
    )
    
    # Close Redis connection
    await redis.close()
    
    return {
        "message": "Performance data refresh has been scheduled",
        "job_id": job.job_id
    }

@router.post("/{brief_id}/resume-processing", response_model=Dict[str, Any])
async def resume_brief_processing(
    brief_id: int,
    request: Request,
    start_from_step: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Resume processing a brief from the point of failure or a specific step."""
    try:
        # Verify brief exists and user has access
        stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
        result = await db.execute(stmt)
        brief = result.scalar_one_or_none()
        
        if not brief:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Brief {brief_id} not found"
            )
            
        # Check user permission
        if not current_user.is_superuser and brief.tenant_id != current_user.default_tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions to resume this brief"
            )
            
        # Only allow resuming if brief is in failed or completed_with_warnings state
        if brief.status not in ["failed", "completed_with_warnings"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Brief cannot be resumed from status: {brief.status}"
            )
            
        # Reset brief status
        brief.status = "processing"
        brief.started_at = datetime.now(UTC) 
        brief.completed_at = None
        
        # Reset error message if present
        if brief.brief_metadata and "error_message" in brief.brief_metadata:
            brief.brief_metadata.pop("error_message")
            
        # Add resume info
        brief.brief_metadata["resumed_at"] = datetime.now(UTC).isoformat()
        brief.brief_metadata["resumed_by"] = current_user.id
        
        # If starting from a specific step, update task chain
        if start_from_step:
            task_chain = BriefTaskChain(brief_id)
            redis = request.app.state.arq_redis
            
            # Reset task statuses from the specified step onwards
            task_chain_data = await task_chain.get_task_chain(redis)
            tasks = task_chain_data.get("tasks", {})
            
            # Find the index of the start_from_step
            task_list = list(tasks.keys())
            try:
                start_index = task_list.index(start_from_step)
                # Reset all tasks from this point
                for task in task_list[start_index:]:
                    await task_chain.update_task_status(redis, task, False)
            except ValueError:
                # If step not found, just continue with normal resume
                pass
        
        await db.commit()
        
        # Generate a unique job ID for the resume job
        resume_job_id = f"brief_resume_{brief_id}_{int(datetime.now(UTC).timestamp())}"
        
        # Queue the resume job
        job = await request.app.state.arq_redis.enqueue_job(
            "process_brief",
            brief_id,
            _queue_name="arq:queue",
            _job_id=resume_job_id
        )
        
        return {
            "status": "resumed",
            "message": f"Brief processing resumed{' from ' + start_from_step if start_from_step else ''}",
            "job_id": resume_job_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resuming brief processing: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error resuming processing: {str(e)}"
        )
