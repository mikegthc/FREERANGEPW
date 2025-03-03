#!/usr/bin/env python3
"""
Script to test AI insights functionality for BriefCompetitor, TrackedPage, and PerformanceMetrics.
"""
import asyncio
import json
import sys
import logging
from pathlib import Path
from datetime import datetime, timedelta

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from src.app.core.db.database import get_db
from src.app.services.ai_service import (
    AIService, 
    CompetitorInsightRequest, 
    TrackedPageInsightRequest,
    PerformanceMetricsInsightRequest
)
from src.app.models.serp import BriefCompetitor, CompetitorSnapshot, CompetitorPage
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import PerformanceMetrics, Brief, PageSnapshot

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def get_test_brief(db: AsyncSession, brief_id: int = None) -> Brief:
    """Get a test brief from the database."""
    if brief_id:
        stmt = select(Brief).where(Brief.id == brief_id)
    else:
        stmt = select(Brief).where(Brief.is_deleted == False).order_by(Brief.created_at.asc()).limit(1)
    
    result = await db.execute(stmt)
    brief = result.scalars().first()
    
    if not brief:
        raise ValueError("No test brief found. Please create a brief first.")
    
    logger.info(f"Using brief: {brief.id} - {brief.title}")
    return brief

async def generate_competitor_insights(db: AsyncSession, brief_competitor_id: int, mock: bool = False):
    """Generate AI insights for a brief competitor."""
    logger.info(f"Generating AI insights for brief competitor {brief_competitor_id}")
    
    # Get competitor data from DB
    stmt = select(BriefCompetitor).where(BriefCompetitor.id == brief_competitor_id)
    result = await db.execute(stmt)
    bc = result.scalars().first()
    
    if not bc:
        logger.info(f"Brief competitor with ID {brief_competitor_id} not found")
        return
        
    # Get the competitor page
    stmt = select(CompetitorPage).where(CompetitorPage.id == bc.competitor_page_id)
    result = await db.execute(stmt)
    competitor_page = result.scalars().first()
    
    if not competitor_page:
        logger.info(f"Competitor page not found for brief competitor {brief_competitor_id}")
        return
    
    # Get the competitor snapshot
    stmt = select(CompetitorSnapshot).where(CompetitorSnapshot.competitor_page_id == competitor_page.id).order_by(CompetitorSnapshot.scraped_at.desc()).limit(1)
    result = await db.execute(stmt)
    latest_snapshot = result.scalars().first()
    
    if not latest_snapshot:
        logger.info(f"No snapshot found for competitor page {competitor_page.id}")
        return
    
    # Generate AI insights
    ai_service = AIService()
    
    # Create request
    request = CompetitorInsightRequest(
        url=competitor_page.url,
        domain=competitor_page.domain,
        content=latest_snapshot.markdown_content or "",
        language=str(bc.brief.language.value)
    )
    
    # Generate insights
    if mock:
        # Mock response for testing
        mock_insights = {
            "language": str(bc.brief.language.value),
            "competitor_strengths": ["Strong brand presence", "Clear value proposition", "Effective use of CTAs"],
            "competitor_weaknesses": ["Limited product information", "Poor mobile experience"],
            "recommendations": ["Highlight your unique features", "Improve mobile responsiveness"]
        }
        insights_json = mock_insights
    else:
        # Generate real insights
        response = await ai_service.generate_competitor_insights(request)
        if response.error:
            logger.error(f"Error generating insights: {response.error}")
            return
        insights_json = response.insights
    
    # Update the database
    stmt = update(BriefCompetitor).where(BriefCompetitor.id == brief_competitor_id).values(
        ai_insights=insights_json
    )
    await db.execute(stmt)
    await db.commit()
    
    logger.info(f"✅ Generated insights for competitor {competitor_page.domain}")
    return insights_json

async def generate_tracked_page_insights(db: AsyncSession, tracked_page_id: int, mock: bool = False):
    """Generate AI insights for a tracked page."""
    logger.info(f"Generating AI insights for tracked page {tracked_page_id}")
    
    # Get tracked page data from DB
    stmt = select(TrackedPage).where(TrackedPage.id == tracked_page_id)
    result = await db.execute(stmt)
    tp = result.scalars().first()
    
    if not tp:
        logger.info(f"Tracked page with ID {tracked_page_id} not found")
        return
    
    # Get the latest snapshot
    stmt = select(PageSnapshot).where(PageSnapshot.tracked_page_id == tracked_page_id).order_by(PageSnapshot.scraped_at.desc()).limit(1)
    result = await db.execute(stmt)
    latest_snapshot = result.scalars().first()
    
    if not latest_snapshot:
        logger.info(f"No snapshot found for tracked page {tracked_page_id}")
        return
    
    # Generate AI insights
    ai_service = AIService()
    
    # Create request
    request = TrackedPageInsightRequest(
        url=tp.main_url,
        title=tp.title or "",
        description=tp.description or "",
        content=latest_snapshot.markdown_content or "",
        tech_data={
            "page_type": str(tp.page_type.value),
            "status": str(tp.status.value)
        },
        language=str(tp.language.value)
    )
    
    # Generate insights
    if mock:
        # Mock response for testing
        mock_insights = {
            "language": str(tp.language.value),
            "page_strengths": ["Good content structure", "Relevant keywords", "Clear headings"],
            "page_weaknesses": ["Missing meta description", "Slow loading time"],
            "recommendations": ["Add meta description", "Optimize images", "Improve page speed"]
        }
        insights_json = mock_insights
    else:
        # Generate real insights
        response = await ai_service.generate_tracked_page_insights(request)
        if response.error:
            logger.error(f"Error generating insights: {response.error}")
            return
        insights_json = response.insights
    
    # Update the database
    stmt = update(TrackedPage).where(TrackedPage.id == tracked_page_id).values(
        ai_insights=insights_json
    )
    await db.execute(stmt)
    await db.commit()
    
    logger.info(f"✅ Generated insights for tracked page {tp.main_url}")
    return insights_json

async def generate_performance_metrics_insights(db: AsyncSession, metrics_id: int, mock: bool = False):
    """Generate AI insights for performance metrics."""
    logger.info(f"Generating AI insights for performance metrics {metrics_id}")
    
    # Get performance metrics data from DB
    stmt = select(PerformanceMetrics).where(PerformanceMetrics.id == metrics_id)
    result = await db.execute(stmt)
    pm = result.scalars().first()
    
    if not pm:
        logger.info(f"Performance metrics with ID {metrics_id} not found")
        return
    
    # Get the related tracked page
    stmt = select(TrackedPage).where(TrackedPage.id == pm.tracked_page_id)
    result = await db.execute(stmt)
    tp = result.scalars().first()
    
    if not tp:
        logger.info(f"Tracked page not found for performance metrics {metrics_id}")
        return
    
    # Generate AI insights
    ai_service = AIService()
    
    # Parse metrics JSON if it's a string
    additional_metrics = pm.metrics
    if isinstance(additional_metrics, str):
        try:
            additional_metrics = json.loads(additional_metrics)
        except json.JSONDecodeError:
            additional_metrics = {}
    
    # Convert list to dictionary if needed
    if isinstance(additional_metrics, list):
        # Convert the list to a dictionary with index keys
        additional_metrics_dict = {f"metric_{i}": metric for i, metric in enumerate(additional_metrics)}
    else:
        additional_metrics_dict = additional_metrics if isinstance(additional_metrics, dict) else {}
    
    # Create request with metrics data
    request = PerformanceMetricsInsightRequest(
        url=tp.main_url,
        time_period=pm.date.strftime("%Y-%m-%d"),
        impressions=pm.impressions,
        clicks=pm.clicks,
        ctr=pm.ctr,
        position=pm.position,
        additional_metrics=additional_metrics_dict,
        language=str(tp.language.value)
    )
    
    # Generate insights
    if mock:
        # Mock response for testing
        mock_insights = {
            "language": str(tp.language.value),
            "performance_summary": f"Page had {pm.impressions} impressions with {pm.clicks} clicks ({pm.ctr:.2f}% CTR) at position {pm.position}.",
            "metrics_evaluation": [
                {"metric": "position", "status": "good", "details": "Position is good for organic traffic growth."},
                {"metric": "impressions", "status": "needs_improvement", "details": "Work on improving visibility."}
            ],
            "recommendations": ["Improve page title for better CTR", "Add structured data markup", "Enhance keyword usage"]
        }
        insights_json = mock_insights
    else:
        # Generate real insights
        response = await ai_service.generate_performance_metrics_insights(request)
        if response.error:
            logger.error(f"Error generating insights: {response.error}")
            return
        insights_json = response.insights
    
    # Update the database
    stmt = update(PerformanceMetrics).where(PerformanceMetrics.id == metrics_id).values(
        ai_insights=insights_json
    )
    await db.execute(stmt)
    await db.commit()
    
    logger.info(f"✅ Generated insights for performance metrics dated {pm.date}")
    return insights_json

async def process_brief(db: AsyncSession, brief_id: int, mock: bool = False):
    """Process all components of a brief."""
    # Get the brief
    stmt = select(Brief).where(Brief.id == brief_id)
    result = await db.execute(stmt)
    brief = result.scalars().first()
    
    if not brief:
        logger.info(f"Brief with ID {brief_id} not found")
        return
        
    logger.info(f"Processing brief: {brief.title} (ID: {brief.id})")
    
    # Get all competitors for this brief
    stmt = select(BriefCompetitor).where(BriefCompetitor.brief_id == brief.id)
    result = await db.execute(stmt)
    competitors = result.scalars().all()
    
    # Process all competitors
    for bc in competitors:
        await generate_competitor_insights(db, bc.id, mock)
    
    # Get all tracked pages for this brief
    stmt = select(TrackedPage).where(TrackedPage.brief_id == brief.id)
    result = await db.execute(stmt)
    tracked_pages = result.scalars().all()
    
    # Process all tracked pages
    for tp in tracked_pages:
        await generate_tracked_page_insights(db, tp.id, mock)
        
        # Process recent performance metrics for this tracked page
        stmt = select(PerformanceMetrics).where(
            PerformanceMetrics.tracked_page_id == tp.id
        ).order_by(PerformanceMetrics.date.desc()).limit(5)
        
        result = await db.execute(stmt)
        metrics = result.scalars().all()
        
        for pm in metrics:
            await generate_performance_metrics_insights(db, pm.id, mock)
    
    logger.info(f"✅ Completed processing brief {brief_id}")

async def main():
    """Main function."""
    # Parse command line arguments
    import argparse
    parser = argparse.ArgumentParser(description="Generate AI insights for brief-related data")
    parser.add_argument("--brief-id", type=int, help="Brief ID to process")
    parser.add_argument("--competitor-id", type=int, help="Specific brief competitor ID to process")
    parser.add_argument("--tracked-page-id", type=int, help="Specific tracked page ID to process")
    parser.add_argument("--metrics-id", type=int, help="Specific performance metrics ID to process")
    parser.add_argument("--mock", action="store_true", help="Use mock AI responses instead of real API calls")
    args = parser.parse_args()
    
    logger.info("Starting AI insights generation test")
    
    async for db in get_db():
        try:
            if args.competitor_id:
                # Process specific competitor
                await generate_competitor_insights(db, args.competitor_id, args.mock)
            
            elif args.tracked_page_id:
                # Process specific tracked page
                await generate_tracked_page_insights(db, args.tracked_page_id, args.mock)
            
            elif args.metrics_id:
                # Process specific performance metrics
                await generate_performance_metrics_insights(db, args.metrics_id, args.mock)
            
            elif args.brief_id:
                # Process all relevant data for a brief
                await process_brief(db, args.brief_id, args.mock)
            
            else:
                # Get default brief if none specified
                brief = await get_test_brief(db)
                logger.info(f"No brief ID specified, using default brief: {brief.id}")
                await process_brief(db, brief.id, args.mock)
                
            logger.info("AI insights generation test completed successfully")
        except Exception as e:
            logger.error(f"Error in test: {str(e)}")
            raise

if __name__ == "__main__":
    asyncio.run(main()) 