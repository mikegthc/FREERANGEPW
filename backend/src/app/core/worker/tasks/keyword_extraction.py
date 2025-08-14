"""Simplified helper functions for keyword extraction refactoring."""

from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from loguru import logger

from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.models.seo import CompetitorAnalysis, KeywordAnalysis


async def _process_keyword_analysis_extraction(
    redis: ArqRedis, document_id: int, force: bool, task_key: str, doc_context: dict
) -> dict[str, Any]:
    """Handle keyword extraction for KeywordAnalysis documents."""
    try:
        logger.info(f"Processing keyword extraction for KeywordAnalysis {document_id}")
        
        # Update progress
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=10, task_name="keyword_extraction"
        )
        
        focus_keyword = doc_context.get("focus_keyword")
        if not focus_keyword:
            logger.warning(f"No focus keyword found for KeywordAnalysis {document_id}")
            await update_task_status(
                redis=redis, task_key=task_key, status="completed", progress=100, 
                task_name="keyword_extraction", result={"keywords": [], "focus_keyword": None}
            )
            return {"keywords": [], "focus_keyword": None, "status": "no_focus_keyword"}
        
        # For KeywordAnalysis, we primarily work with the focus keyword
        keywords = [focus_keyword]
        
        # Update progress
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=50, task_name="keyword_extraction"
        )
        
        # Store result in analysis_metadata
        async with optimized_transaction_pattern() as session:
            ka = await session.get(KeywordAnalysis, document_id)
            if ka:
                if not ka.analysis_metadata:
                    ka.analysis_metadata = {}
                
                ka.analysis_metadata["keyword_extraction"] = {
                    "focus_keyword": focus_keyword,
                    "extracted_keywords": keywords,
                    "extraction_method": "focus_keyword_based",
                    "completed_at": str(datetime.now(UTC)),
                }
                await session.commit()
        
        # Complete the task
        result = {
            "keywords": keywords,
            "focus_keyword": focus_keyword,
            "extraction_method": "focus_keyword_based",
            "status": "completed"
        }
        
        await update_task_status(
            redis=redis, task_key=task_key, status="completed", progress=100, 
            task_name="keyword_extraction", result=result
        )
        
        logger.info(f"Completed keyword extraction for KeywordAnalysis {document_id}")
        return result
        
    except Exception as e:
        logger.error(f"Error in keyword extraction for KeywordAnalysis {document_id}: {e}")
        await update_task_status(
            redis=redis, task_key=task_key, status="failed", progress=0, 
            task_name="keyword_extraction", error=str(e)
        )
        raise


async def _process_competitor_analysis_extraction(
    redis: ArqRedis, document_id: int, force: bool, task_key: str, doc_context: dict
) -> dict[str, Any]:
    """Handle keyword extraction for CompetitorAnalysis documents."""
    try:
        logger.info(f"Processing keyword extraction for CompetitorAnalysis {document_id}")
        
        # Update progress
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=10, task_name="keyword_extraction"
        )
        
        focus_keyword = doc_context.get("focus_keyword")
        if not focus_keyword:
            logger.warning(f"No focus keyword found for CompetitorAnalysis {document_id}")
            await update_task_status(
                redis=redis, task_key=task_key, status="completed", progress=100, 
                task_name="keyword_extraction", result={"keywords": [], "focus_keyword": None}
            )
            return {"keywords": [], "focus_keyword": None, "status": "no_focus_keyword"}
        
        # For CompetitorAnalysis, we could extract keywords from competitor content in the future
        # For now, just use the focus keyword
        keywords = [focus_keyword]
        
        # Update progress
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=50, task_name="keyword_extraction"
        )
        
        # Store result in analysis_metadata
        async with optimized_transaction_pattern() as session:
            ca = await session.get(CompetitorAnalysis, document_id)
            if ca:
                if not ca.analysis_metadata:
                    ca.analysis_metadata = {}
                
                ca.analysis_metadata["keyword_extraction"] = {
                    "focus_keyword": focus_keyword,
                    "extracted_keywords": keywords,
                    "extraction_method": "focus_keyword_based",
                    "completed_at": str(datetime.now(UTC)),
                    "note": "Future enhancement: extract from competitor content"
                }
                await session.commit()
        
        # Complete the task
        result = {
            "keywords": keywords,
            "focus_keyword": focus_keyword,
            "extraction_method": "focus_keyword_based",
            "status": "completed"
        }
        
        await update_task_status(
            redis=redis, task_key=task_key, status="completed", progress=100, 
            task_name="keyword_extraction", result=result
        )
        
        logger.info(f"Completed keyword extraction for CompetitorAnalysis {document_id}")
        return result
        
    except Exception as e:
        logger.error(f"Error in keyword extraction for CompetitorAnalysis {document_id}: {e}")
        await update_task_status(
            redis=redis, task_key=task_key, status="failed", progress=0, 
            task_name="keyword_extraction", error=str(e)
        )
        raise
