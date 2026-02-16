from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from loguru import logger
from sqlalchemy import String, and_, func, or_, select
from sqlalchemy import cast as sa_cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, with_polymorphic

from src.app.api.dependencies import get_current_user, get_default_tenant
from src.app.core.db.database import get_db
from src.app.core.utils.select_querying import apply_filters_select
from src.app.crud import (
    crud_documents,
)
from src.app.models.enums import DocumentType
from src.app.models.seo import (
    Brief,
    CompetitorAnalysis,
    ContentOptimization,
    Document,
    DocumentRelation,
    KeywordAnalysis,
)
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.tracked_page import TrackedPage
from src.app.models.user import User
from src.app.schemas.document import (
    BriefDocumentResponse,
    CompetitorAnalysisDocumentResponse,
    ContentOptimizationDocumentResponse,
    DocumentListResponse,
    DocumentResponse,
    KeywordAnalysisDocumentResponse,
)
from src.app.schemas.document_base import DocumentUpdate

router = APIRouter(tags=["documents"])


@router.get("", response_model=DocumentListResponse)
async def get_documents(
    request: Request,
    tenant_id: int | None = None,
    d_type: Annotated[
        DocumentType | None, Query(description="Filter by document type")
    ] = None,
    skip: int = 0,
    limit: int = 100,
    search: str | None = None,
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> DocumentListResponse:
    # 1️⃣ polymorphic selectable: rows become Brief, ContentOptimization, KeywordAnalysis, or CompetitorAnalysis objects
    Doc = with_polymorphic(
        Document,
        [Brief, ContentOptimization, KeywordAnalysis, CompetitorAnalysis],
    )

    # 2️⃣ aliases
    DocRelBrief = aliased(DocumentRelation)
    BriefForCO = aliased(Brief)
    TrackedPageForBrief = aliased(TrackedPage)
    TrackedPageForCO = aliased(TrackedPage)

    base_q = (
        select(Doc)
        .outerjoin(User, Doc.created_by_id == User.id)
        # parent Brief of a ContentOptimization (via DocumentRelation)
        .outerjoin(
            DocRelBrief,
            and_(
                Doc.type == DocumentType.CONTENT_OPTIMIZATION,
                DocRelBrief.source_document_id == Doc.id,
                DocRelBrief.relation_type == DocumentType.BRIEF,
                DocRelBrief.is_deleted.is_(False),
            ),
        )
        .outerjoin(
            BriefForCO,
            BriefForCO.id == DocRelBrief.target_document_id,
        )
        .where(Doc.is_deleted.is_(False), Doc.display.is_(True))
    )

    # 3️⃣ permissions
    if not current_user.is_superuser:
        base_q = base_q.join(
            TenantUser,
            Doc.tenant_id == TenantUser.tenant_id,
        ).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted.is_(False),
        )

    # 4️⃣ tenant and type filter
    if tenant_id:
        base_q = base_q.where(Doc.tenant_id == tenant_id)

    if d_type:
        base_q = base_q.where(Doc.type == d_type)

    # 5️⃣ status filter (assuming Document has a status column)
    if status is not None:
        base_q = base_q.where(Doc.status == status)

    # 6️⃣ search filter
    if search := (search or "").strip():
        like = f"%{search}%"

        # joins for search (briefs and COs)
        base_q = (
            base_q.outerjoin(
                TrackedPageForBrief,
                and_(
                    Doc.type == DocumentType.BRIEF,
                    TrackedPageForBrief.document_id == Doc.id,
                ),
            )
            .outerjoin(
                TrackedPageForCO,
                and_(
                    Doc.type == DocumentType.CONTENT_OPTIMIZATION,
                    TrackedPageForCO.document_id == BriefForCO.id,
                ),
            )
            .where(
                or_(
                    # BRIEF: id prefix, own text, tracked page URL
                    and_(
                        Doc.type == DocumentType.BRIEF,
                        or_(
                            sa_cast(Doc.id, String).like(f"{search}%"),
                            Doc.title.ilike(like),
                            Doc.description.ilike(like),
                            Doc.focus_keyword.ilike(like),
                            TrackedPageForBrief.main_url.ilike(like),
                        ),
                    ),
                    # CONTENT_OPTIMIZATION:
                    #   id prefix + parent brief text + tracked page URL (via parent brief)
                    and_(
                        Doc.type == DocumentType.CONTENT_OPTIMIZATION,
                        or_(
                            sa_cast(Doc.id, String).like(f"{search}%"),
                            BriefForCO.title.ilike(like),
                            BriefForCO.description.ilike(like),
                            BriefForCO.focus_keyword.ilike(like),
                            TrackedPageForCO.main_url.ilike(like),
                        ),
                    ),
                    # KEYWORD_ANALYSIS: id prefix + own text fields
                    and_(
                        Doc.type == DocumentType.KEYWORD_ANALYSIS,
                        or_(
                            sa_cast(Doc.id, String).like(f"{search}%"),
                            Doc.title.ilike(like),
                            Doc.description.ilike(like),
                            Doc.focus_keyword.ilike(like),
                        ),
                    ),
                    # COMPETITOR_ANALYSIS: id prefix + own text fields
                    and_(
                        Doc.type == DocumentType.COMPETITOR_ANALYSIS,
                        or_(
                            sa_cast(Doc.id, String).like(f"{search}%"),
                            Doc.title.ilike(like),
                            Doc.description.ilike(like),
                            Doc.focus_keyword.ilike(like),
                        ),
                    ),
                )
            )
        )

    # 7️⃣ generic field filters / ordering
    base_q = apply_filters_select(
        base_q,
        Document,  # or Doc, depending on how apply_filters_select is implemented
        request.query_params,
        reserved_keys={
            "order_by",
            "limit",
            "skip",
            "offset",
            "page",
            "size",
            "tenant_id",
            "search",
            "status",
            "d_type",
        },
    )

    # 8️⃣ pagination & fetch
    total_stmt = base_q.with_only_columns(func.count()).order_by(None)
    total: int = (await db.scalar(total_stmt)) or 0

    list_stmt = base_q.order_by(Doc.created_at.desc()).offset(skip).limit(limit)
    results = (await db.scalars(list_stmt)).all()

    # 9️⃣ polymorphic response encoding
    items: list[DocumentResponse] = []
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
            raise ValueError(f"Unknown document type: {type(obj)}")

    return DocumentListResponse(items=items, skip=skip, limit=limit, total=total)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Get a single document by ID."""

    # 1️⃣ polymorphic selectable
    Doc = with_polymorphic(
        Document,
        [Brief, ContentOptimization, KeywordAnalysis, CompetitorAnalysis],
    )

    # 2️⃣ base query with soft-delete check
    base_q = select(Doc).where(Doc.id == document_id, Doc.is_deleted.is_(False))

    # 3️⃣ permissions (same logic as list)
    if not current_user.is_superuser:
        base_q = base_q.join(
            TenantUser,
            Doc.tenant_id == TenantUser.tenant_id,
        ).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted.is_(False),
        )

    result = await db.execute(base_q)
    obj = result.scalar_one_or_none()

    if obj is None:
        raise HTTPException(status_code=404, detail="Document not found")

    # 4️⃣ polymorphic response encoding (same mapping as in get_documents / update_document)
    if isinstance(obj, Brief):
        return BriefDocumentResponse.model_validate(obj)
    elif isinstance(obj, ContentOptimization):
        return ContentOptimizationDocumentResponse.model_validate(obj)
    elif isinstance(obj, KeywordAnalysis):
        return KeywordAnalysisDocumentResponse.model_validate(obj)
    elif isinstance(obj, CompetitorAnalysis):
        return CompetitorAnalysisDocumentResponse.model_validate(obj)
    else:
        # Shouldn't happen if your polymorphic mapping is correct
        raise HTTPException(
            status_code=500,
            detail=f"Unknown document type: {type(obj)}",
        )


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


@router.put("/{document_id}", response_model=DocumentResponse)
async def update_document(
    document_id: int,
    document: DocumentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Update a specific document."""
    if (db_document := await crud_documents.get(db, id=document_id)) is None:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        updated_document = await crud_documents.update(
            db, db_obj=db_document, obj_in=document
        )

        # Map ORM type -> schema type
        if isinstance(updated_document, Brief):
            return BriefDocumentResponse.model_validate(updated_document)
        elif isinstance(updated_document, ContentOptimization):
            return ContentOptimizationDocumentResponse.model_validate(updated_document)
        elif isinstance(updated_document, KeywordAnalysis):
            return KeywordAnalysisDocumentResponse.model_validate(updated_document)
        elif isinstance(updated_document, CompetitorAnalysis):
            return CompetitorAnalysisDocumentResponse.model_validate(updated_document)
        else:
            raise ValueError(f"Unknown document type: {type(updated_document)}")

    except Exception as e:
        logger.error(f"Error updating document {document_id}: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
