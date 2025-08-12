"""KeywordAnalysis API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.worker.utils import queue_task
from src.app.models.seo import KeywordAnalysis
from src.app.models.user import User
from src.app.schemas.keyword_analysis import (
    KeywordAnalysisCreate,
    KeywordAnalysisResponse,
    KeywordAnalysisUpdate,
)

router = APIRouter(tags=["keyword-analysis"])


@router.post(
    "",
    response_model=KeywordAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_keyword_analysis(
    keyword_analysis_data: KeywordAnalysisCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KeywordAnalysisResponse:
    """Create a new KeywordAnalysis document."""
    try:
        async with optimized_transaction_pattern() as session:
            # Create KeywordAnalysis document
            ka = KeywordAnalysis(
                tenant_id=keyword_analysis_data.tenant_id,
                title=keyword_analysis_data.title,
                description=keyword_analysis_data.description,
                focus_keyword=keyword_analysis_data.focus_keyword,
                status="draft",
                created_by_id=current_user.id,
                analysis_metadata=keyword_analysis_data.analysis_metadata or {},
            )
            
            session.add(ka)
            await session.flush()  # Get the ID
            await session.commit()
            
            # Refresh to get all fields
            await session.refresh(ka)
            
            return KeywordAnalysisResponse.model_validate(ka)
            
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating KeywordAnalysis: {str(e)}"
        )


@router.get("/{keyword_analysis_id}", response_model=KeywordAnalysisResponse)
async def get_keyword_analysis(
    keyword_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KeywordAnalysisResponse:
    """Get a KeywordAnalysis document by ID."""
    async with optimized_transaction_pattern() as session:
        result = await session.execute(
            select(KeywordAnalysis).where(
                KeywordAnalysis.id == keyword_analysis_id,
                KeywordAnalysis.is_deleted.is_(False)
            )
        )
        ka = result.scalar_one_or_none()
        
        if not ka:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="KeywordAnalysis not found"
            )
            
        return KeywordAnalysisResponse.model_validate(ka)


@router.put("/{keyword_analysis_id}", response_model=KeywordAnalysisResponse)
async def update_keyword_analysis(
    keyword_analysis_id: int,
    update_data: KeywordAnalysisUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KeywordAnalysisResponse:
    """Update a KeywordAnalysis document."""
    try:
        async with optimized_transaction_pattern() as session:
            result = await session.execute(
                select(KeywordAnalysis).where(
                    KeywordAnalysis.id == keyword_analysis_id,
                    KeywordAnalysis.is_deleted.is_(False)
                )
            )
            ka = result.scalar_one_or_none()
            
            if not ka:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="KeywordAnalysis not found"
                )
            
            # Update fields
            update_dict = update_data.model_dump(exclude_unset=True)
            for field, value in update_dict.items():
                setattr(ka, field, value)
            
            ka.updated_by_id = current_user.id
            await session.commit()
            await session.refresh(ka)
            
            return KeywordAnalysisResponse.model_validate(ka)
            
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating KeywordAnalysis: {str(e)}"
        )


@router.post("/{keyword_analysis_id}/process", status_code=status.HTTP_202_ACCEPTED)
async def process_keyword_analysis(
    keyword_analysis_id: int,
    force: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Start processing a KeywordAnalysis document."""
    # Verify the KeywordAnalysis exists
    async with optimized_transaction_pattern() as session:
        result = await session.execute(
            select(KeywordAnalysis).where(
                KeywordAnalysis.id == keyword_analysis_id,
                KeywordAnalysis.is_deleted.is_(False)
            )
        )
        ka = result.scalar_one_or_none()
        
        if not ka:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="KeywordAnalysis not found"
            )
    
    try:
        # Queue the processing task
        job_id = await queue_task(
            task_name="process_keyword_analysis_with_graph",
            task_args=[keyword_analysis_id, force],
            priority=1,
        )
        
        return {
            "message": f"KeywordAnalysis {keyword_analysis_id} processing started",
            "job_id": str(job_id),
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error starting KeywordAnalysis processing: {str(e)}"
        )


@router.get("/{keyword_analysis_id}/processing-status", response_model=dict[str, object])
async def get_keyword_analysis_processing_status(
    keyword_analysis_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Get processing status for a KeywordAnalysis document from Redis."""
    # Validate document
    async with optimized_transaction_pattern(db) as session:
        result = await session.execute(
            select(KeywordAnalysis).where(
                KeywordAnalysis.id == keyword_analysis_id,
                KeywordAnalysis.is_deleted.is_(False)
            )
        )
        ka = result.scalar_one_or_none()
        if not ka:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KeywordAnalysis not found")

    redis = request.app.state.arq_redis
    context_id = f"keyword_analysis_{keyword_analysis_id}"
    graph_key = f"task_graph:{context_id}"

    try:
        # Read graph metadata
        graph_data = await redis.hgetall(graph_key)
        graph_data = {
            (k.decode() if isinstance(k, bytes) else k): (v.decode() if isinstance(v, bytes) else v)
            for k, v in graph_data.items()
        }

        # Read task statuses
        task_pattern = f"task:{context_id}:*"
        task_keys = await redis.keys(task_pattern)
        tasks: dict[str, dict[str, object]] = {}
        for key in task_keys:
            k = key.decode() if isinstance(key, bytes) else key
            name = k.split(":")[-1]
            data = await redis.hgetall(key)
            data = {
                (dk.decode() if isinstance(dk, bytes) else dk): (dv.decode() if isinstance(dv, bytes) else dv)
                for dk, dv in data.items()
            }
            tasks[name] = data

        # Compute progress
        completed = sum(1 for t in tasks.values() if t.get("status") == "completed")
        total = max(len(tasks), int(graph_data.get("task_count", 0)) or 0)
        progress = int(completed / total * 100) if total else 0

        return {
            "document_id": keyword_analysis_id,
            "document_type": "keyword_analysis",
            "status": graph_data.get("status", "unknown"),
            "progress": progress,
            "tasks": tasks,
            "start_time": graph_data.get("start_time"),
            "end_time": graph_data.get("end_time"),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read processing status: {str(e)}")

@router.delete("/{keyword_analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_keyword_analysis(
    keyword_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a KeywordAnalysis document."""
    try:
        async with optimized_transaction_pattern(db) as session:
            result = await session.execute(
                select(KeywordAnalysis).where(
                    KeywordAnalysis.id == keyword_analysis_id,
                    KeywordAnalysis.is_deleted.is_(False)
                )
            )
            ka = result.scalar_one_or_none()
            
            if not ka:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="KeywordAnalysis not found"
                )
            
            ka.is_deleted = True
            ka.updated_by_id = current_user.id
            await session.commit()
            
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting KeywordAnalysis: {str(e)}"
        )