"""Tests for DocumentCRUD and DocumentResourceCRUD operations.

This module tests the Document and DocumentResource repository layers including all BaseCRUD methods and custom
DocumentResourceCRUD methods.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.document import crud_document_resources, crud_documents
from src.app.models.enums import DocumentType
from src.app.schemas.document_base import DocumentUpdate
from src.app.schemas.document_resource import DocumentResourceCreate, DocumentResourceUpdate
from tests.factories.seo import (
    BriefFactory,
    CompetitorAnalysisFactory,
    ContentOptimizationFactory,
    DocumentFactory,
    DocumentResourceFactory,
    KeywordAnalysisFactory,
)

# =============================================================================
# PART 1: DocumentCRUD Tests (BaseCRUD methods only)
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentCRUDGet:
    """Tests for DocumentCRUD.get() method."""

    async def test_get_existing_document(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns an existing document."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_documents.get(db_session, id=document.id)

        assert result is not None
        assert result.id == document.id
        assert result.tenant_id == test_tenant.id

    async def test_get_nonexistent_document_returns_none(
        self,
        db_session: AsyncSession,
    ):
        """Test that get() returns None for nonexistent ID."""
        result = await crud_documents.get(db_session, id=99999)

        assert result is None

    async def test_get_soft_deleted_excluded_by_default(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() excludes soft-deleted documents by default."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            is_deleted=True,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_documents.get(db_session, id=document.id)

        assert result is None

    async def test_get_soft_deleted_with_include_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns soft-deleted documents when include_deleted=True."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            is_deleted=True,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_documents.get(db_session, id=document.id, include_deleted=True)

        assert result is not None
        assert result.id == document.id
        assert result.is_deleted is True

    async def test_get_polymorphic_brief(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns Brief subtype correctly."""
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        result = await crud_documents.get(db_session, id=brief.id)

        assert result is not None
        assert result.type == DocumentType.BRIEF

    async def test_get_polymorphic_content_optimization(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns ContentOptimization subtype correctly."""
        content_opt = ContentOptimizationFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(content_opt)
        await db_session.commit()
        await db_session.refresh(content_opt)

        result = await crud_documents.get(db_session, id=content_opt.id)

        assert result is not None
        assert result.type == DocumentType.CONTENT_OPTIMIZATION

    async def test_get_polymorphic_keyword_analysis(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns KeywordAnalysis subtype correctly."""
        keyword_analysis = KeywordAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(keyword_analysis)
        await db_session.commit()
        await db_session.refresh(keyword_analysis)

        result = await crud_documents.get(db_session, id=keyword_analysis.id)

        assert result is not None
        assert result.type == DocumentType.KEYWORD_ANALYSIS

    async def test_get_polymorphic_competitor_analysis(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns CompetitorAnalysis subtype correctly."""
        competitor_analysis = CompetitorAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(competitor_analysis)
        await db_session.commit()
        await db_session.refresh(competitor_analysis)

        result = await crud_documents.get(db_session, id=competitor_analysis.id)

        assert result is not None
        assert result.type == DocumentType.COMPETITOR_ANALYSIS


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentCRUDGetMulti:
    """Tests for DocumentCRUD.get_multi() method."""

    async def test_get_multi_returns_all_documents(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() returns multiple documents."""
        documents = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(3)]
        for doc in documents:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.get_multi(db_session)

        assert len(result) == 3

    async def test_get_multi_pagination_skip(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() respects skip parameter."""
        documents = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(5)]
        for doc in documents:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.get_multi(db_session, skip=2)

        assert len(result) == 3

    async def test_get_multi_pagination_limit(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() respects limit parameter."""
        documents = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(5)]
        for doc in documents:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.get_multi(db_session, limit=2)

        assert len(result) == 2

    async def test_get_multi_pagination_skip_and_limit(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() respects both skip and limit parameters."""
        documents = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(5)]
        for doc in documents:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.get_multi(db_session, skip=1, limit=2)

        assert len(result) == 2

    async def test_get_multi_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() excludes soft-deleted documents by default."""
        active_docs = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(2)]
        deleted_docs = [
            DocumentFactory.build(tenant=test_tenant, created_by=test_user, is_deleted=True) for _ in range(2)
        ]
        for doc in active_docs + deleted_docs:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.get_multi(db_session)

        assert len(result) == 2
        for doc in result:
            assert doc.is_deleted is False

    async def test_get_multi_includes_soft_deleted_with_flag(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() includes soft-deleted documents when flagged."""
        active_docs = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(2)]
        deleted_docs = [
            DocumentFactory.build(tenant=test_tenant, created_by=test_user, is_deleted=True) for _ in range(2)
        ]
        for doc in active_docs + deleted_docs:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.get_multi(db_session, include_deleted=True)

        assert len(result) == 4

    async def test_get_multi_returns_mixed_polymorphic_types(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() returns all polymorphic document types."""
        brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        content_opt = ContentOptimizationFactory.build(tenant=test_tenant, created_by=test_user)
        keyword_analysis = KeywordAnalysisFactory.build(tenant=test_tenant, created_by=test_user)

        db_session.add_all([brief, content_opt, keyword_analysis])
        await db_session.commit()

        result = await crud_documents.get_multi(db_session)

        assert len(result) == 3
        types = {doc.type for doc in result}
        assert DocumentType.BRIEF in types
        assert DocumentType.CONTENT_OPTIMIZATION in types
        assert DocumentType.KEYWORD_ANALYSIS in types

    async def test_get_multi_empty_result(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_multi() returns empty list when no documents exist."""
        result = await crud_documents.get_multi(db_session)

        assert len(result) == 0
        assert isinstance(result, (list, tuple))


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentCRUDUpdate:
    """Tests for DocumentCRUD.update() method."""

    async def test_update_document_with_schema(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a document with a Pydantic schema."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Original Title",
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        update_data = DocumentUpdate(title="Updated Title")

        result = await crud_documents.update(db_session, db_obj=document, obj_in=update_data)

        assert result.title == "Updated Title"
        assert result.id == document.id

    async def test_update_document_with_dict(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a document with a dict."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Original Title",
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        update_data = {"title": "Dict Updated Title", "status": "published"}

        result = await crud_documents.update(db_session, db_obj=document, obj_in=update_data)

        assert result.title == "Dict Updated Title"
        assert result.status == "published"

    async def test_update_only_specified_fields(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that update only modifies specified fields."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Original Title",
            description="Original Description",
            status="draft",
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        update_data = DocumentUpdate(title="Only Title Changed")

        result = await crud_documents.update(db_session, db_obj=document, obj_in=update_data)

        assert result.title == "Only Title Changed"
        assert result.description == "Original Description"
        assert result.status == "draft"


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentCRUDDelete:
    """Tests for DocumentCRUD.delete() method."""

    async def test_soft_delete_document(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that delete() performs soft delete by default."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_documents.delete(db_session, id=document.id)

        assert result is not None
        assert result.is_deleted is True

        # Should not be found without include_deleted
        fetched = await crud_documents.get(db_session, id=document.id)
        assert fetched is None

    async def test_soft_delete_can_still_be_fetched_with_flag(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that soft-deleted documents can still be retrieved with include_deleted."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        await crud_documents.delete(db_session, id=document.id)

        fetched = await crud_documents.get(db_session, id=document.id, include_deleted=True)
        assert fetched is not None
        assert fetched.is_deleted is True

    async def test_hard_delete_document(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that delete() with hard_delete=True physically removes the record."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)
        document_id = document.id

        result = await crud_documents.delete(db_session, id=document_id, hard_delete=True)

        assert result is not None

        # Should not be found even with include_deleted
        fetched = await crud_documents.get(db_session, id=document_id, include_deleted=True)
        assert fetched is None

    async def test_delete_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
    ):
        """Test that delete() returns None for nonexistent ID."""
        result = await crud_documents.delete(db_session, id=99999)

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentCRUDExists:
    """Tests for DocumentCRUD.exists() method."""

    async def test_exists_true_for_existing_document(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that exists() returns True for existing document."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_documents.exists(db_session, document.id)

        assert result is True

    async def test_exists_false_for_nonexistent_document(
        self,
        db_session: AsyncSession,
    ):
        """Test that exists() returns False for nonexistent ID."""
        result = await crud_documents.exists(db_session, 99999)

        assert result is False

    async def test_exists_false_for_soft_deleted_by_default(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that exists() returns False for soft-deleted documents by default."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            is_deleted=True,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_documents.exists(db_session, document.id)

        assert result is False

    async def test_exists_true_for_soft_deleted_with_flag(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that exists() returns True for soft-deleted documents when flagged."""
        document = DocumentFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            is_deleted=True,
        )
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_documents.exists(db_session, document.id, include_deleted=True)

        assert result is True


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentCRUDCount:
    """Tests for DocumentCRUD.count() method."""

    async def test_count_documents(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that count() returns the correct count."""
        documents = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(3)]
        for doc in documents:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.count(db_session)

        assert result == 3

    async def test_count_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that count() excludes soft-deleted documents by default."""
        active_docs = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(2)]
        deleted_docs = [
            DocumentFactory.build(tenant=test_tenant, created_by=test_user, is_deleted=True) for _ in range(3)
        ]
        for doc in active_docs + deleted_docs:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.count(db_session)

        assert result == 2

    async def test_count_includes_soft_deleted_with_flag(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that count() includes soft-deleted documents when flagged."""
        active_docs = [DocumentFactory.build(tenant=test_tenant, created_by=test_user) for _ in range(2)]
        deleted_docs = [
            DocumentFactory.build(tenant=test_tenant, created_by=test_user, is_deleted=True) for _ in range(3)
        ]
        for doc in active_docs + deleted_docs:
            db_session.add(doc)
        await db_session.commit()

        result = await crud_documents.count(db_session, include_deleted=True)

        assert result == 5

    async def test_count_returns_zero_when_empty(
        self,
        db_session: AsyncSession,
    ):
        """Test that count() returns 0 when no documents exist."""
        result = await crud_documents.count(db_session)

        assert result == 0


# =============================================================================
# PART 2: DocumentResourceCRUD Tests (BaseCRUD + Custom Methods)
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDGet:
    """Tests for DocumentResourceCRUD.get() method."""

    async def test_get_existing_resource(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns an existing document resource."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(document=document)
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)

        result = await crud_document_resources.get(db_session, id=resource.id)

        assert result is not None
        assert result.id == resource.id
        assert result.document_id == document.id

    async def test_get_nonexistent_resource_returns_none(
        self,
        db_session: AsyncSession,
    ):
        """Test that get() returns None for nonexistent ID."""
        result = await crud_document_resources.get(db_session, id=99999)

        assert result is None

    async def test_get_soft_deleted_excluded_by_default(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() excludes soft-deleted resources by default."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(document=document, is_deleted=True)
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)

        result = await crud_document_resources.get(db_session, id=resource.id)

        assert result is None

    async def test_get_soft_deleted_with_include_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get() returns soft-deleted resources when include_deleted=True."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(document=document, is_deleted=True)
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)

        result = await crud_document_resources.get(db_session, id=resource.id, include_deleted=True)

        assert result is not None
        assert result.is_deleted is True


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDGetMulti:
    """Tests for DocumentResourceCRUD.get_multi() method."""

    async def test_get_multi_returns_all_resources(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() returns multiple resources."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resources = [DocumentResourceFactory.build(document=document) for _ in range(3)]
        for res in resources:
            db_session.add(res)
        await db_session.commit()

        result = await crud_document_resources.get_multi(db_session)

        assert len(result) == 3

    async def test_get_multi_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_multi() excludes soft-deleted resources by default."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        active_resources = [DocumentResourceFactory.build(document=document) for _ in range(2)]
        deleted_resources = [DocumentResourceFactory.build(document=document, is_deleted=True) for _ in range(2)]
        for res in active_resources + deleted_resources:
            db_session.add(res)
        await db_session.commit()

        result = await crud_document_resources.get_multi(db_session)

        assert len(result) == 2


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDCreate:
    """Tests for DocumentResourceCRUD.create() method."""

    async def test_create_resource_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test successful document resource creation."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource_data = DocumentResourceCreate(
            document_id=document.id,
            resource_type="image",
            content={"url": "https://example.com/image.png", "alt": "Test image"},
        )

        result = await crud_document_resources.create(db_session, obj_in=resource_data)

        assert result is not None
        assert result.id is not None
        assert result.document_id == document.id
        assert result.resource_type == "image"
        assert result.content is not None
        assert result.content["url"] == "https://example.com/image.png"

    async def test_create_resource_with_complex_content(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test creating a resource with complex JSONB content."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        complex_content = {
            "metadata": {
                "source": "api",
                "version": "1.0",
            },
            "data": [1, 2, 3],
            "nested": {"level1": {"level2": "value"}},
        }

        resource_data = DocumentResourceCreate(
            document_id=document.id,
            resource_type="analysis_result",
            content=complex_content,
        )

        result = await crud_document_resources.create(db_session, obj_in=resource_data)

        assert result.content == complex_content


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDUpdate:
    """Tests for DocumentResourceCRUD.update() method."""

    async def test_update_resource_content(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a document resource's content."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(
            document=document,
            content={"original": "data"},
        )
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)

        update_data = DocumentResourceUpdate(content={"updated": "data"})

        result = await crud_document_resources.update(db_session, db_obj=resource, obj_in=update_data)

        assert result.content == {"updated": "data"}

    async def test_update_resource_type(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a document resource's type."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(
            document=document,
            resource_type="image",
        )
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)

        update_data = DocumentResourceUpdate(resource_type="link")

        result = await crud_document_resources.update(db_session, db_obj=resource, obj_in=update_data)

        assert result.resource_type == "link"


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDDelete:
    """Tests for DocumentResourceCRUD.delete() method."""

    async def test_soft_delete_resource(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that delete() performs soft delete by default."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(document=document)
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)

        result = await crud_document_resources.delete(db_session, id=resource.id)

        assert result is not None
        assert result.is_deleted is True

    async def test_hard_delete_resource(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that delete() with hard_delete=True physically removes the record."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(document=document)
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)
        resource_id = resource.id

        result = await crud_document_resources.delete(db_session, id=resource_id, hard_delete=True)

        assert result is not None

        # Should not be found even with include_deleted
        fetched = await crud_document_resources.get(db_session, id=resource_id, include_deleted=True)
        assert fetched is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDExists:
    """Tests for DocumentResourceCRUD.exists() method."""

    async def test_exists_true_for_existing_resource(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that exists() returns True for existing resource."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resource = DocumentResourceFactory.build(document=document)
        db_session.add(resource)
        await db_session.commit()
        await db_session.refresh(resource)

        result = await crud_document_resources.exists(db_session, resource.id)

        assert result is True

    async def test_exists_false_for_nonexistent_resource(
        self,
        db_session: AsyncSession,
    ):
        """Test that exists() returns False for nonexistent ID."""
        result = await crud_document_resources.exists(db_session, 99999)

        assert result is False


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDCount:
    """Tests for DocumentResourceCRUD.count() method."""

    async def test_count_resources(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that count() returns the correct count."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        resources = [DocumentResourceFactory.build(document=document) for _ in range(4)]
        for res in resources:
            db_session.add(res)
        await db_session.commit()

        result = await crud_document_resources.count(db_session)

        assert result == 4


# =============================================================================
# PART 3: DocumentResourceCRUD Custom Methods
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDGetByDocument:
    """Tests for DocumentResourceCRUD.get_by_document() custom method."""

    async def test_get_by_document_returns_resources_for_document(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_by_document() returns all resources for a specific document."""
        document1 = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        document2 = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add_all([document1, document2])
        await db_session.commit()
        await db_session.refresh(document1)
        await db_session.refresh(document2)

        # Create resources for document1
        for _ in range(3):
            resource = DocumentResourceFactory.build(document=document1)
            db_session.add(resource)

        # Create resources for document2
        for _ in range(2):
            resource = DocumentResourceFactory.build(document=document2)
            db_session.add(resource)

        await db_session.commit()

        result = await crud_document_resources.get_by_document(db_session, document_id=document1.id)

        assert len(result) == 3
        for res in result:
            assert res.document_id == document1.id

    async def test_get_by_document_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_by_document() excludes soft-deleted resources."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create active resources
        for _ in range(2):
            resource = DocumentResourceFactory.build(document=document)
            db_session.add(resource)

        # Create deleted resources
        for _ in range(2):
            resource = DocumentResourceFactory.build(document=document, is_deleted=True)
            db_session.add(resource)

        await db_session.commit()

        result = await crud_document_resources.get_by_document(db_session, document_id=document.id)

        assert len(result) == 2
        for res in result:
            assert res.is_deleted is False

    async def test_get_by_document_ordered_by_created_at_desc(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_by_document() returns resources ordered by created_at descending."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create resources with different timestamps
        for i in range(3):
            resource = DocumentResourceFactory.build(
                document=document,
                resource_type=f"type_{i}",
            )
            resource.created_at = datetime.now(UTC) - timedelta(hours=i)
            db_session.add(resource)

        await db_session.commit()

        result = await crud_document_resources.get_by_document(db_session, document_id=document.id)

        assert len(result) == 3
        # Most recent first
        for i in range(len(result) - 1):
            assert result[i].created_at >= result[i + 1].created_at

    async def test_get_by_document_empty_result(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_by_document() returns empty list when no resources exist."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_document_resources.get_by_document(db_session, document_id=document.id)

        assert len(result) == 0
        assert isinstance(result, (list, tuple))

    async def test_get_by_document_nonexistent_document(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_by_document() returns empty list for nonexistent document."""
        result = await crud_document_resources.get_by_document(db_session, document_id=99999)

        assert len(result) == 0


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDGetAllByType:
    """Tests for DocumentResourceCRUD.get_all_by_type() custom method."""

    async def test_get_all_by_type_filters_by_type(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_all_by_type() filters resources by type."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create resources with different types
        for _ in range(3):
            resource = DocumentResourceFactory.build(document=document, resource_type="image")
            db_session.add(resource)

        for _ in range(2):
            resource = DocumentResourceFactory.build(document=document, resource_type="link")
            db_session.add(resource)

        await db_session.commit()

        result = await crud_document_resources.get_all_by_type(
            db_session, document_id=document.id, resource_type="image"
        )

        assert len(result) == 3
        for res in result:
            assert res.resource_type == "image"

    async def test_get_all_by_type_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_all_by_type() excludes soft-deleted resources."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create active resources
        for _ in range(2):
            resource = DocumentResourceFactory.build(document=document, resource_type="image")
            db_session.add(resource)

        # Create deleted resource
        deleted_resource = DocumentResourceFactory.build(document=document, resource_type="image", is_deleted=True)
        db_session.add(deleted_resource)

        await db_session.commit()

        result = await crud_document_resources.get_all_by_type(
            db_session, document_id=document.id, resource_type="image"
        )

        assert len(result) == 2

    async def test_get_all_by_type_ordered_by_created_at_desc(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_all_by_type() returns resources ordered by created_at descending."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        for i in range(3):
            resource = DocumentResourceFactory.build(
                document=document,
                resource_type="analysis",
            )
            resource.created_at = datetime.now(UTC) - timedelta(hours=i)
            db_session.add(resource)

        await db_session.commit()

        result = await crud_document_resources.get_all_by_type(
            db_session, document_id=document.id, resource_type="analysis"
        )

        assert len(result) == 3
        for i in range(len(result) - 1):
            assert result[i].created_at >= result[i + 1].created_at

    async def test_get_all_by_type_empty_result(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_all_by_type() returns empty list when no matching resources exist."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create resources with different type
        resource = DocumentResourceFactory.build(document=document, resource_type="link")
        db_session.add(resource)
        await db_session.commit()

        result = await crud_document_resources.get_all_by_type(
            db_session, document_id=document.id, resource_type="image"
        )

        assert len(result) == 0

    async def test_get_all_by_type_respects_document_id(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_all_by_type() only returns resources for specified document."""
        document1 = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        document2 = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add_all([document1, document2])
        await db_session.commit()
        await db_session.refresh(document1)
        await db_session.refresh(document2)

        # Create resources for both documents
        resource1 = DocumentResourceFactory.build(document=document1, resource_type="image")
        resource2 = DocumentResourceFactory.build(document=document2, resource_type="image")
        db_session.add_all([resource1, resource2])
        await db_session.commit()

        result = await crud_document_resources.get_all_by_type(
            db_session, document_id=document1.id, resource_type="image"
        )

        assert len(result) == 1
        assert result[0].document_id == document1.id


@pytest.mark.asyncio
@pytest.mark.crud
class TestDocumentResourceCRUDGetLatestByType:
    """Tests for DocumentResourceCRUD.get_latest_by_type() custom method."""

    async def test_get_latest_by_type_returns_most_recent(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_latest_by_type() returns the most recent resource of a type."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create older resource
        older_resource = DocumentResourceFactory.build(
            document=document,
            resource_type="analysis",
            content={"version": "old"},
        )
        older_resource.created_at = datetime.now(UTC) - timedelta(hours=2)
        db_session.add(older_resource)

        # Create newer resource
        newer_resource = DocumentResourceFactory.build(
            document=document,
            resource_type="analysis",
            content={"version": "new"},
        )
        newer_resource.created_at = datetime.now(UTC) - timedelta(hours=1)
        db_session.add(newer_resource)

        # Create newest resource
        newest_resource = DocumentResourceFactory.build(
            document=document,
            resource_type="analysis",
            content={"version": "newest"},
        )
        newest_resource.created_at = datetime.now(UTC)
        db_session.add(newest_resource)

        await db_session.commit()
        await db_session.refresh(newest_resource)

        result = await crud_document_resources.get_latest_by_type(
            db_session, document_id=document.id, resource_type="analysis"
        )

        assert result is not None
        assert result.content is not None
        assert result.content["version"] == "newest"

    async def test_get_latest_by_type_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_latest_by_type() excludes soft-deleted resources."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create older active resource
        active_resource = DocumentResourceFactory.build(
            document=document,
            resource_type="analysis",
            content={"version": "active"},
        )
        active_resource.created_at = datetime.now(UTC) - timedelta(hours=1)
        db_session.add(active_resource)

        # Create newer but deleted resource
        deleted_resource = DocumentResourceFactory.build(
            document=document,
            resource_type="analysis",
            content={"version": "deleted"},
            is_deleted=True,
        )
        deleted_resource.created_at = datetime.now(UTC)
        db_session.add(deleted_resource)

        await db_session.commit()

        result = await crud_document_resources.get_latest_by_type(
            db_session, document_id=document.id, resource_type="analysis"
        )

        assert result is not None
        assert result.content is not None
        assert result.content["version"] == "active"

    async def test_get_latest_by_type_returns_none_when_not_found(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_latest_by_type() returns None when no matching resource exists."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        result = await crud_document_resources.get_latest_by_type(
            db_session, document_id=document.id, resource_type="nonexistent"
        )

        assert result is None

    async def test_get_latest_by_type_respects_type_filter(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_latest_by_type() only considers resources of specified type."""
        document = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)

        # Create newer resource of different type
        other_type_resource = DocumentResourceFactory.build(
            document=document,
            resource_type="other",
            content={"type": "other"},
        )
        other_type_resource.created_at = datetime.now(UTC)
        db_session.add(other_type_resource)

        # Create older resource of target type
        target_resource = DocumentResourceFactory.build(
            document=document,
            resource_type="analysis",
            content={"type": "analysis"},
        )
        target_resource.created_at = datetime.now(UTC) - timedelta(hours=1)
        db_session.add(target_resource)

        await db_session.commit()

        result = await crud_document_resources.get_latest_by_type(
            db_session, document_id=document.id, resource_type="analysis"
        )

        assert result is not None
        assert result.content is not None
        assert result.content["type"] == "analysis"
        assert result.resource_type == "analysis"

    async def test_get_latest_by_type_respects_document_id(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_latest_by_type() only considers resources for specified document."""
        document1 = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        document2 = DocumentFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add_all([document1, document2])
        await db_session.commit()
        await db_session.refresh(document1)
        await db_session.refresh(document2)

        # Create newer resource for document2
        doc2_resource = DocumentResourceFactory.build(
            document=document2,
            resource_type="analysis",
            content={"doc": "2"},
        )
        doc2_resource.created_at = datetime.now(UTC)
        db_session.add(doc2_resource)

        # Create older resource for document1
        doc1_resource = DocumentResourceFactory.build(
            document=document1,
            resource_type="analysis",
            content={"doc": "1"},
        )
        doc1_resource.created_at = datetime.now(UTC) - timedelta(hours=1)
        db_session.add(doc1_resource)

        await db_session.commit()

        result = await crud_document_resources.get_latest_by_type(
            db_session, document_id=document1.id, resource_type="analysis"
        )

        assert result is not None
        assert result.content is not None
        assert result.content["doc"] == "1"
        assert result.document_id == document1.id

    async def test_get_latest_by_type_returns_none_for_nonexistent_document(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_latest_by_type() returns None for nonexistent document."""
        result = await crud_document_resources.get_latest_by_type(
            db_session, document_id=99999, resource_type="analysis"
        )

        assert result is None
