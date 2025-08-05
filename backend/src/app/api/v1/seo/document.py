from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, with_polymorphic

from src.app.api.dependencies import get_current_user, get_default_tenant
from src.app.core.db.database import get_db
from src.app.models.enums import DocumentType
from src.app.models.seo import Brief, CompetitorAnalysis, ContentOptimization, Document, KeywordAnalysis
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.tracked_page import TrackedPage
from src.app.models.user import User
from src.app.schemas.document import (
    BriefDocumentResponse,
    CompetitorAnalysisDocumentResponse,
    ContentOptimizationDocumentResponse,
    DocumentListResponse,
    KeywordAnalysisDocumentResponse,
)

router = APIRouter(tags=["documents"])


@router.get("", response_model=DocumentListResponse)
async def get_documents(
    tenant_id: int | None = None,
    d_type: Annotated[DocumentType | None, Query(description="Filter by document type")] = None,
    skip: int = 0,
    limit: int = 100,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> DocumentListResponse:
    # 1️⃣ polymorphic selectable: rows become Brief, ContentOptimization, KeywordAnalysis, or CompetitorAnalysis objects
    Doc = with_polymorphic(Document, [Brief, ContentOptimization, KeywordAnalysis, CompetitorAnalysis])

    # 2️⃣ optional aliases for the parent Brief of every analysis type (used in search)
    BriefForCO = aliased(Brief)
    BriefForKA = aliased(Brief) 
    BriefForCA = aliased(Brief)

    base_q = (
        select(Doc)
        .outerjoin(User, Doc.created_by_id == User.id)
        # Join the parent brief for CO rows (harmless LEFT JOIN for Brief rows)
        .outerjoin(
            BriefForCO,
            and_(
                Doc.type == DocumentType.CONTENT_OPTIMIZATION,
                ContentOptimization.brief_id == BriefForCO.id,
            ),
        )
        # Join the parent brief for KeywordAnalysis rows
        .outerjoin(
            BriefForKA,
            and_(
                Doc.type == DocumentType.KEYWORD_ANALYSIS,
                KeywordAnalysis.brief_id == BriefForKA.id,
            ),
        )
        # Join the parent brief for CompetitorAnalysis rows
        .outerjoin(
            BriefForCA,
            and_(
                Doc.type == DocumentType.COMPETITOR_ANALYSIS,
                CompetitorAnalysis.brief_id == BriefForCA.id,
            ),
        )
        # Every document (of any kind) must *itself* be not‑deleted
        .where(Doc.is_deleted.is_(False))
    )

    # 3️⃣  permission: user must belong to the document’s tenant
    if not current_user.is_superuser:
        base_q = base_q.join(
            TenantUser,
            Doc.tenant_id == TenantUser.tenant_id,
        ).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted.is_(False),
        )

    # 4️⃣  tenant filter (query param) – now one simple predicate
    if tenant_id:
        base_q = base_q.where(Doc.tenant_id == tenant_id)

    if d_type:
        base_q = base_q.where(Doc.type == d_type)

    # 5️⃣  search filter
    if search := (search or "").strip():
        like = f"%{search}%"

        # Add TrackedPage joins for all analysis types
        TrackedPageForCO = aliased(TrackedPage)
        TrackedPageForKA = aliased(TrackedPage)
        TrackedPageForCA = aliased(TrackedPage)
        
        base_q = (base_q
            .outerjoin(TrackedPageForCO, TrackedPageForCO.brief_id == BriefForCO.id)
            .outerjoin(TrackedPageForKA, TrackedPageForKA.brief_id == BriefForKA.id)
            .outerjoin(TrackedPageForCA, TrackedPageForCA.brief_id == BriefForCA.id)
            .where(
                or_(
                    # match directly on Brief rows
                    and_(
                        Doc.type == DocumentType.BRIEF,
                        or_(
                            Doc.title.ilike(like),
                            Doc.description.ilike(like),
                            Doc.focus_keyword.ilike(like),
                        ),
                    ),
                    # match on ContentOptimization rows (and parent brief's TrackedPage)
                    and_(
                        Doc.type == DocumentType.CONTENT_OPTIMIZATION,
                        or_(
                            Doc.title.ilike(like),
                            Doc.description.ilike(like),
                            Doc.focus_keyword.ilike(like),
                            TrackedPageForCO.main_url.ilike(like),
                        ),
                    ),
                    # match on KeywordAnalysis rows (and parent brief's TrackedPage)
                    and_(
                        Doc.type == DocumentType.KEYWORD_ANALYSIS,
                        or_(
                            Doc.title.ilike(like),
                            Doc.description.ilike(like),
                            Doc.focus_keyword.ilike(like),
                            TrackedPageForKA.main_url.ilike(like),
                        ),
                    ),
                    # match on CompetitorAnalysis rows (and parent brief's TrackedPage)
                    and_(
                        Doc.type == DocumentType.COMPETITOR_ANALYSIS,
                        or_(
                            Doc.title.ilike(like),
                            Doc.description.ilike(like),
                            Doc.focus_keyword.ilike(like),
                            TrackedPageForCA.main_url.ilike(like),
                        ),
                    ),
                )
            )
        )

    # 6️⃣  pagination & fetch
    total_stmt = base_q.with_only_columns(func.count()).order_by(None)
    total: int = (await db.scalar(total_stmt)) or 0

    list_stmt = base_q.order_by(Doc.created_at.desc()).offset(skip).limit(limit)
    results = (await db.scalars(list_stmt)).all()

    # 7️⃣  polymorphic response encoding
    items = []
    for obj in results:
        if isinstance(obj, Brief):
            items.append(BriefDocumentResponse.model_validate(obj))
        elif isinstance(obj, ContentOptimization):
            items.append(ContentOptimizationDocumentResponse.model_validate(obj))
        elif isinstance(obj, KeywordAnalysis):
            items.append(KeywordAnalysisDocumentResponse.model_validate(obj))
        elif isinstance(obj, CompetitorAnalysis):
            items.append(CompetitorAnalysisDocumentResponse.model_validate(obj))
        else:
            # This should not happen with proper polymorphic setup
            raise ValueError(f"Unknown document type: {type(obj)}")

    return DocumentListResponse(items=items, skip=skip, limit=limit, total=total)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a brief."""
    result = await db.execute(select(Document).where(Document.id == document_id, Document.is_deleted.is_(False)))
    db_document = result.scalar_one_or_none()
    if not db_document:
        raise HTTPException(status_code=404, detail="Document not found")

    db_document.is_deleted = True
    await db.commit()
    return
