"""Tests for ContentOptimizationCRUD and PageContentCRUD operations.

This module tests the ContentOptimization and PageContent repository layers including create, read, update, delete, and
list operations.
"""

import pytest
from faker import Faker
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.core.utils.common import get_lexorank, get_n_lexorank
from src.app.crud.content_optimization import (
    crud_content_optimization,
    crud_page_content,
)
from src.app.models.seo import Brief, ContentOptimization, PageContent, PageSnapshot
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User
from src.app.schemas.content_optimization import (
    ContentOptimizationCreate,
    MultiPageContentCreate,
    PageContentCreate,
    PageContentReferencableUpdate,
    PageContentUpdate,
)
from src.app.models.enums import DocumentType
from tests.factories.seo import (
    BriefFactory,
    ContentOptimizationFactory,
    DocumentRelationFactory,
    EditablePageContentFactory,
)
from tests.factories.user import TenantFactory, UserFactory

faker = Faker()

# =============================================================================
# ContentOptimizationCRUD Tests
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestContentOptimizationCRUDCreate:
    """Tests for ContentOptimizationCRUD.create() method."""

    async def test_create_success(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        test_tenant_user: TenantUser,
    ):
        """Test successful ContentOptimization creation with valid brief_id and tenant_id."""
        user = test_tenant_user.user
        tenant = test_tenant_user.tenant
        test_brief.tenant = tenant
        await db_session.commit()

        create_data = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=tenant.id,
            created_by_id=user.id,
        )
        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        assert content_opt is not None
        assert content_opt.id is not None
        assert content_opt.brief_id == test_brief.id
        assert content_opt.tenant_id == tenant.id
        assert content_opt.created_by_id == user.id
        assert content_opt.title == test_brief.title
        assert content_opt.description == test_brief.description

    async def test_create_with_custom_title_description(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief: Brief,
    ):
        """Test ContentOptimization creation with custom title and description."""
        custom_title = "Custom Title"
        custom_description = "Custom Description"

        tenant = test_tenant_user.tenant
        user = test_tenant_user.user
        test_brief.tenant = tenant
        await db_session.commit()

        create_data = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=tenant.id,
            created_by_id=user.id,
            title=custom_title,
            description=custom_description,
        )

        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        assert content_opt.title == custom_title
        assert content_opt.description == custom_description

    async def test_create_without_tenant_id_fails(
        self,
        db_session: AsyncSession,
        test_user: User,
        test_brief: Brief,
    ):
        """Test that ContentOptimization creation without tenant_id fails with HTTPException 400."""
        create_data = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=None,
            created_by_id=test_user.id,
        )

        with pytest.raises(HTTPException) as exc_info:
            await crud_content_optimization.create(db_session, obj_in=create_data)

        assert exc_info.value.status_code == 400
        assert "tenant_id is required" in exc_info.value.detail

    async def test_create_without_brief_id_fails(
        self,
        test_tenant: Tenant,
        test_user: User,
    ):
        """Test that ContentOptimization creation without brief_id fails with schema validation."""
        from pydantic import ValidationError

        # Schema requires exactly one of brief_id or brief
        with pytest.raises(ValidationError) as exc_info:
            ContentOptimizationCreate(
                brief_id=None,
                tenant_id=test_tenant.id,
                created_by_id=test_user.id,
            )

        assert "Exactly one of brief_id or brief must be provided" in str(exc_info.value)

    async def test_create_with_nonexistent_tenant_fails(
        self,
        db_session: AsyncSession,
        test_user: User,
        test_brief: Brief,
    ):
        """Test that ContentOptimization creation with non-existent tenant_id fails with HTTPException 404."""
        create_data = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=99999,
            created_by_id=test_user.id,
        )

        with pytest.raises(HTTPException) as exc_info:
            await crud_content_optimization.create(db_session, obj_in=create_data)

        assert exc_info.value.status_code == 404
        assert "Tenant not found" in exc_info.value.detail

    async def test_create_with_nonexistent_brief_fails(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ):
        """Test that ContentOptimization creation with non-existent brief_id fails with HTTPException 404."""
        create_data = ContentOptimizationCreate(
            brief_id=99999,
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )

        with pytest.raises(HTTPException) as exc_info:
            await crud_content_optimization.create(db_session, obj_in=create_data)

        assert exc_info.value.status_code == 404
        assert "Brief not found" in exc_info.value.detail

    async def test_create_without_created_by_id_fails(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_brief: Brief,
    ):
        """Test that ContentOptimization creation without created_by_id fails with HTTPException 400."""

        # Since ContentOptimizationCreate requires exactly one of brief_id or brief,
        # let's create it with brief_id and verify the CRUD layer validates created_by_id
        test_brief.tenant = test_tenant
        await db_session.commit()

        create_data = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=test_tenant.id,
            created_by_id=None,
        )

        with pytest.raises(HTTPException) as exc_info:
            await crud_content_optimization.create(db_session, obj_in=create_data)

        assert exc_info.value.status_code == 400
        assert "created_by_id is required" in exc_info.value.detail

    async def test_create_sets_timestamps(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief: Brief,
    ):
        """Test that ContentOptimization creation sets UTC timestamps."""
        tenant = test_tenant_user.tenant
        user = test_tenant_user.user
        test_brief.tenant = tenant
        await db_session.commit()

        create_data = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=tenant.id,
            created_by_id=user.id,
        )

        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        assert content_opt.created_at is not None
        assert content_opt.updated_at is not None
        assert content_opt.created_at.tzinfo is not None


@pytest.mark.asyncio
@pytest.mark.crud
class TestContentOptimizationCRUDInitializeFromBrief:
    """Tests for ContentOptimizationCRUD.initialize_from_brief() method."""

    async def test_initialize_from_brief_success(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        test_brief_with_snapshot: Brief,
    ):
        """Test that initialize_from_brief populates page_snapshot_id and page_contents."""
        # Create content optimization

        create_data = ContentOptimizationCreate(
            brief_id=test_brief_with_snapshot.id,
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )
        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        # Initialize from brief
        initialized = await crud_content_optimization.initialize_from_brief(db_session, content_opt)
        stmt = (
            select(ContentOptimization)
            .where(ContentOptimization.id == initialized.id)
            .options(selectinload(ContentOptimization.page_contents))
        )
        initialized = (await db_session.execute(stmt)).scalar_one()

        assert initialized.status == "draft"
        assert content_opt.page_snapshot_id == initialized.page_snapshot_id
        assert content_opt.brief_id == test_brief_with_snapshot.id
        assert len(initialized.page_contents) == 5

    async def test_initialize_from_brief_idempotent(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        test_brief_with_snapshot: Brief,
    ):
        """Test that calling initialize_from_brief twice returns the same object."""
        # Create content optimization
        create_data = ContentOptimizationCreate(
            brief_id=test_brief_with_snapshot.id,
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )
        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        # Initialize twice
        first = await crud_content_optimization.initialize_from_brief(db_session, content_opt)

        stmt = (
            select(ContentOptimization)
            .where(ContentOptimization.id == first.id)
            .options(selectinload(ContentOptimization.page_contents))
        )
        first = (await db_session.execute(stmt)).scalar_one()

        first_snapshot_id = first.page_snapshot_id
        first_page_contents_count = len(first.page_contents)

        pc_ids = [pc.id for pc in first.page_contents]

        second = await crud_content_optimization.initialize_from_brief(db_session, first)
        stmt = (
            select(ContentOptimization)
            .where(ContentOptimization.id == second.id)
            .options(selectinload(ContentOptimization.page_contents))
        )
        second = (await db_session.execute(stmt)).scalar_one()

        assert second.page_snapshot_id == first_snapshot_id
        assert len(second.page_contents) == first_page_contents_count
        assert [pc.id for pc in second.page_contents] == pc_ids

    async def test_initialize_from_brief_no_snapshot(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief: Brief,
    ):
        """Test that initialize_from_brief returns unchanged object if no snapshot exists."""
        # Create content optimization with brief that has no snapshot

        test_brief.tenant = test_tenant_user.tenant
        await db_session.commit()

        create_data = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=test_tenant_user.tenant.id,
            created_by_id=test_tenant_user.user.id,
        )
        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        # Initialize from brief (should not change anything)
        result = await crud_content_optimization.initialize_from_brief(db_session, content_opt)

        assert result.page_snapshot_id is None

    async def test_initialize_clones_page_content_correctly(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
        test_brief_with_snapshot,
    ):
        """Test that initialize_from_brief clones all PageContent fields properly."""
        # Create content optimization
        create_data = ContentOptimizationCreate(
            brief_id=test_brief_with_snapshot.id,
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )
        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        # Initialize from brief
        initialized = await crud_content_optimization.initialize_from_brief(db_session, content_opt)
        stmt = (
            select(ContentOptimization)
            .where(ContentOptimization.id == initialized.id)
            .options(selectinload(ContentOptimization.page_contents))
        )
        initialized = (await db_session.execute(stmt)).scalar_one()

        # Verify cloned fields
        for page_content in initialized.page_contents:
            assert page_content.document_id == initialized.id
            assert page_content.type is not None
            assert page_content.position is not None
            assert page_content.content is not None
            assert page_content.is_deleted is False

    async def test_initialize_sets_status_to_draft(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief_with_snapshot: Brief,
    ):
        """Test that initialize_from_brief sets status to 'draft'."""
        # Create content optimization
        test_brief_with_snapshot.tenant = test_tenant_user.tenant
        await db_session.commit()

        create_data = ContentOptimizationCreate(
            brief_id=test_brief_with_snapshot.id,
            tenant_id=test_tenant_user.tenant.id,
            created_by_id=test_tenant_user.user.id,
        )
        content_opt = await crud_content_optimization.create(db_session, obj_in=create_data)

        # Initialize from brief
        initialized = await crud_content_optimization.initialize_from_brief(db_session, content_opt)

        assert initialized.status == "draft"


@pytest.mark.asyncio
@pytest.mark.crud
class TestContentOptimizationCRUDGetByTenant:
    """Tests for ContentOptimizationCRUD.get_by_tenant() method."""

    async def test_get_by_tenant_success(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief,
    ):
        """Test that get_by_tenant returns ContentOptimizations for the tenant."""
        tenant = test_tenant_user.tenant
        user = test_tenant_user.user
        test_brief.tenant = tenant
        await db_session.commit()

        # Create multiple content optimizations
        for _ in range(3):
            create_data = ContentOptimizationCreate(
                brief_id=test_brief.id,
                tenant_id=tenant.id,
                created_by_id=user.id,
            )
            await crud_content_optimization.create(db_session, obj_in=create_data)

        # Get by tenant
        results = await crud_content_optimization.get_by_tenant(db_session, tenant_id=tenant.id)

        assert len(results) == 3
        assert all(r.tenant_id == tenant.id for r in results)

    async def test_get_by_tenant_empty(
        self,
        db_session: AsyncSession,
        test_tenant,
    ):
        """Test that get_by_tenant returns empty list when no ContentOptimizations exist."""
        results = await crud_content_optimization.get_by_tenant(db_session, tenant_id=test_tenant.id)

        assert results == []

    async def test_get_by_tenant_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief,
    ):
        """Test that get_by_tenant excludes soft-deleted ContentOptimizations."""
        tenant = test_tenant_user.tenant
        user = test_tenant_user.user
        test_brief.tenant = tenant
        await db_session.commit()

        # Create content optimizations
        create_data1 = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=tenant.id,
            created_by_id=user.id,
        )
        co1 = await crud_content_optimization.create(db_session, obj_in=create_data1)

        create_data2 = ContentOptimizationCreate(
            brief_id=test_brief.id,
            tenant_id=tenant.id,
            created_by_id=user.id,
        )
        await crud_content_optimization.create(db_session, obj_in=create_data2)

        # Soft delete the first one
        await crud_content_optimization.delete(db_session, id=co1.id)

        # Get by tenant
        results = await crud_content_optimization.get_by_tenant(db_session, tenant_id=tenant.id)

        assert len(results) == 1

    async def test_get_by_tenant_pagination(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief,
    ):
        """Test that get_by_tenant skip/limit work correctly."""
        tenant = test_tenant_user.tenant
        user = test_tenant_user.user
        test_brief.tenant = tenant
        await db_session.commit()

        # Create 5 content optimizations
        for _ in range(5):
            create_data = ContentOptimizationCreate(
                brief_id=test_brief.id,
                tenant_id=tenant.id,
                created_by_id=user.id,
            )
            await crud_content_optimization.create(db_session, obj_in=create_data)

        # Test pagination
        results = await crud_content_optimization.get_by_tenant(db_session, tenant_id=tenant.id, skip=2, limit=2)

        assert len(results) == 2

    async def test_get_by_tenant_isolates_tenants(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that get_by_tenant provides multi-tenant isolation."""
        # Create two tenants
        tenant1 = TenantFactory.build(name="Tenant 1")
        tenant2 = TenantFactory.build(name="Tenant 2")
        db_session.add_all([tenant1, tenant2])
        await db_session.commit()

        # Create briefs for each tenant
        brief1 = BriefFactory.build(tenant=tenant1, created_by=test_user)
        brief2 = BriefFactory.build(tenant=tenant2, created_by=test_user)
        db_session.add_all([brief1, brief2])
        await db_session.commit()

        # Create content optimizations for each tenant
        for _ in range(3):
            co1 = ContentOptimizationFactory.build(
                tenant=tenant1,
                created_by=test_user,
            )
            db_session.add(co1)
            db_session.add(
                DocumentRelationFactory.build(
                    source_document=co1,
                    target_document=brief1,
                    relation_type=DocumentType.BRIEF,
                )
            )
        await db_session.commit()

        for _ in range(2):
            co2 = ContentOptimizationFactory.build(
                tenant=tenant2,
                created_by=test_user,
            )
            db_session.add(co2)
            db_session.add(
                DocumentRelationFactory.build(
                    source_document=co2,
                    target_document=brief2,
                    relation_type=DocumentType.BRIEF,
                )
            )
        await db_session.commit()

        # Get by tenant 1
        tenant1_results = await crud_content_optimization.get_by_tenant(db_session, tenant_id=tenant1.id)

        assert len(tenant1_results) == 3
        assert all(r.tenant_id == tenant1.id for r in tenant1_results)


@pytest.mark.asyncio
@pytest.mark.crud
class TestContentOptimizationCRUDGetMultiByOwner:
    """Tests for ContentOptimizationCRUD.get_multi_by_owner() method."""

    async def test_get_multi_by_owner_success(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief,
    ):
        """Test that get_multi_by_owner returns ContentOptimizations by creator."""
        tenant = test_tenant_user.tenant
        test_brief.tenant = tenant
        await db_session.commit()

        # Create two users
        user1 = UserFactory.build()
        user2 = UserFactory.build()
        db_session.add_all([user1, user2])
        await db_session.commit()

        # Create content optimizations for each user
        for _ in range(3):
            co1 = ContentOptimizationFactory.build(
                tenant=tenant,
                created_by=user1,
            )
            db_session.add(co1)
            db_session.add(
                DocumentRelationFactory.build(
                    source_document=co1,
                    target_document=test_brief,
                    relation_type=DocumentType.BRIEF,
                )
            )
        await db_session.commit()

        for _ in range(2):
            co2 = ContentOptimizationFactory.build(
                tenant=tenant,
                created_by=user2,
            )
            db_session.add(co2)
            db_session.add(
                DocumentRelationFactory.build(
                    source_document=co2,
                    target_document=test_brief,
                    relation_type=DocumentType.BRIEF,
                )
            )
        await db_session.commit()

        # Get by owner
        user1_results = await crud_content_optimization.get_multi_by_owner(db_session, owner_id=user1.id)

        assert len(user1_results) == 3
        assert all(r.created_by_id == user1.id for r in user1_results)

    async def test_get_multi_by_owner_pagination(
        self,
        db_session: AsyncSession,
        test_tenant_user: TenantUser,
        test_brief,
    ):
        """Test that get_multi_by_owner skip/limit work correctly."""
        tenant = test_tenant_user.tenant
        user = test_tenant_user.user
        test_brief.tenant = tenant
        await db_session.commit()

        # Create 5 content optimizations
        for _ in range(5):
            co = ContentOptimizationFactory.build(
                created_by=user,
            )
            db_session.add(co)
            db_session.add(
                DocumentRelationFactory.build(
                    source_document=co,
                    target_document=test_brief,
                    relation_type=DocumentType.BRIEF,
                )
            )
        await db_session.commit()

        # Test pagination
        results = await crud_content_optimization.get_multi_by_owner(db_session, owner_id=user.id, skip=1, limit=3)

        assert len(results) == 3


# =============================================================================
# PageContentCRUD Tests
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDCreate:
    """Tests for PageContentCRUD.create() method."""

    async def test_create_success(
        self,
        db_session: AsyncSession,
        test_content_optimization: ContentOptimization,
    ):
        """Test successful PageContent creation returns EditablePageContent."""
        create_data = PageContentCreate(
            content_optimization_id=test_content_optimization.id,
            type="paragraph",
            content="Test paragraph content",
        )

        page_content = await crud_page_content.create(db_session, obj_in=create_data)

        assert page_content is not None
        assert page_content.id is not None
        assert page_content.document_id == test_content_optimization.id
        assert page_content.type == "paragraph"
        assert page_content.content == "Test paragraph content"
        assert page_content.position is not None

    async def test_create_with_position_between(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test PageContent creation with position between prev and next."""
        # Create first and last page contents
        positions = get_n_lexorank(n=2)
        pc1 = EditablePageContentFactory.build(
            document_id=test_content_optimization.id,
            position=positions[0],
            type="paragraph",
            content="First",
        )
        pc2 = EditablePageContentFactory.build(
            document_id=test_content_optimization.id,
            position=positions[1],
            type="paragraph",
            content="Last",
        )
        db_session.add_all([pc1, pc2])
        await db_session.commit()

        # Create content between
        create_data = PageContentCreate(
            content_optimization_id=test_content_optimization.id,
            type="paragraph",
            content="Middle",
            prev_position=positions[0],
            next_position=positions[1],
        )

        new_pc = await crud_page_content.create(db_session, obj_in=create_data)

        assert new_pc.position > positions[0]
        assert new_pc.position < positions[1]

    async def test_create_with_only_prev_position(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test PageContent creation with position after prev."""
        # Create first page content
        prev_pos = get_lexorank()
        pc1 = EditablePageContentFactory.build(
            document_id=test_content_optimization.id,
            position=prev_pos,
            type="paragraph",
            content="First",
        )
        db_session.add(pc1)
        await db_session.commit()

        # Create content after
        create_data = PageContentCreate(
            content_optimization_id=test_content_optimization.id,
            type="paragraph",
            content="After",
            prev_position=prev_pos,
        )

        new_pc = await crud_page_content.create(db_session, obj_in=create_data)

        assert new_pc.position > prev_pos

    async def test_create_with_only_next_position(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test PageContent creation with position before next."""
        # Create last page content
        next_pos = get_lexorank()
        pc1 = EditablePageContentFactory.build(
            document_id=test_content_optimization.id,
            position=next_pos,
            type="paragraph",
            content="Last",
        )
        db_session.add(pc1)
        await db_session.commit()

        # Create content before
        create_data = PageContentCreate(
            content_optimization_id=test_content_optimization.id,
            type="paragraph",
            content="Before",
            next_position=next_pos,
        )

        new_pc = await crud_page_content.create(db_session, obj_in=create_data)

        assert new_pc.position < next_pos

    async def test_create_nonexistent_content_optimization_fails(
        self,
        db_session: AsyncSession,
    ):
        """Test that PageContent creation with non-existent ContentOptimization fails with HTTPException 404."""
        create_data = PageContentCreate(
            content_optimization_id=99999,
            type="paragraph",
            content="Test content",
        )

        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.create(db_session, obj_in=create_data)

        assert exc_info.value.status_code == 404
        assert "ContentOptimization not found" in exc_info.value.detail

    async def test_create_deleted_content_optimization_fails(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test that PageContent creation with deleted ContentOptimization fails with HTTPException 404."""
        # Soft delete the content optimization
        await crud_content_optimization.delete(db_session, id=test_content_optimization.id)

        create_data = PageContentCreate(
            content_optimization_id=test_content_optimization.id,
            type="paragraph",
            content="Test content",
        )

        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.create(db_session, obj_in=create_data)

        assert exc_info.value.status_code == 404


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDMultiCreate:
    """Tests for PageContentCRUD.multi_create() method."""

    async def test_multi_create_success(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test successful creation of multiple PageContent items with distributed positions."""
        page_contents = [PageContentCreate(type="heading", content=f"Heading {i}", level=2) for i in range(3)]
        multi_create_data = MultiPageContentCreate(page_contents=page_contents)

        results = await crud_page_content.multi_create(
            db_session,
            obj_in=multi_create_data,
            content_optimization_id=test_content_optimization.id,
        )

        assert len(results) == 3
        # Verify positions are in ascending order
        positions = [r.position for r in results]
        assert positions == sorted(positions)

    async def test_multi_create_with_bounds(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test multi_create with prev/next position bounds."""
        # Create boundary page contents
        positions = get_n_lexorank(n=2)
        pc1 = EditablePageContentFactory.build(
            document_id=test_content_optimization.id,
            position=positions[0],
            type="paragraph",
            content="First",
        )
        pc2 = EditablePageContentFactory.build(
            document_id=test_content_optimization.id,
            position=positions[1],
            type="paragraph",
            content="Last",
        )
        db_session.add_all([pc1, pc2])
        await db_session.commit()

        # Create contents between
        page_contents = [PageContentCreate(type="paragraph", content=f"Content {i}") for i in range(3)]
        multi_create_data = MultiPageContentCreate(
            page_contents=page_contents,
            prev_position=positions[0],
            next_position=positions[1],
        )

        results = await crud_page_content.multi_create(
            db_session,
            obj_in=multi_create_data,
            content_optimization_id=test_content_optimization.id,
        )

        assert len(results) == 3
        # All positions should be between bounds
        for r in results:
            assert r.position > positions[0]
            assert r.position < positions[1]

    async def test_multi_create_single_item(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test multi_create works for n=1."""
        page_contents = [PageContentCreate(type="paragraph", content="Single item")]
        multi_create_data = MultiPageContentCreate(page_contents=page_contents)

        results = await crud_page_content.multi_create(
            db_session,
            obj_in=multi_create_data,
            content_optimization_id=test_content_optimization.id,
        )

        assert len(results) == 1
        assert results[0].content == "Single item"

    async def test_multi_create_preserves_order(
        self,
        db_session: AsyncSession,
        test_content_optimization,
    ):
        """Test multi_create preserves input order in positions."""
        page_contents = [PageContentCreate(type="paragraph", content=f"Item {i}") for i in range(5)]
        multi_create_data = MultiPageContentCreate(page_contents=page_contents)

        results = await crud_page_content.multi_create(
            db_session,
            obj_in=multi_create_data,
            content_optimization_id=test_content_optimization.id,
        )

        # Verify content order matches input
        for i, r in enumerate(results):
            assert r.content == f"Item {i}"


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDMultiGet:
    """Tests for PageContentCRUD.multi_get() method."""

    async def test_multi_get_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_get returns all requested items."""
        co = test_content_optimization_with_page_contents
        ids = [pc.id for pc in co.page_contents[:3]]

        results = await crud_page_content.multi_get(db_session, db_ids=ids)

        assert len(results) == 3
        assert {r.id for r in results} == set(ids)

    async def test_multi_get_preserves_order(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_get preserves input ID order."""
        co = test_content_optimization_with_page_contents
        ids = [pc.id for pc in co.page_contents[:3]]
        reversed_ids = list(reversed(ids))

        results = await crud_page_content.multi_get(db_session, db_ids=reversed_ids)

        result_ids = [r.id for r in results]
        assert result_ids == reversed_ids

    async def test_multi_get_empty_ids(
        self,
        db_session: AsyncSession,
    ):
        """Test multi_get returns empty list for empty ids."""
        results = await crud_page_content.multi_get(db_session, db_ids=[])

        assert results == []

    async def test_multi_get_partial_not_found_fails(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_get fails with HTTPException 404 if any ID not found."""
        co = test_content_optimization_with_page_contents
        ids = [co.page_contents[0].id, 99999]

        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.multi_get(db_session, db_ids=ids)

        assert exc_info.value.status_code == 404
        assert "One or more PageContent items not found" in exc_info.value.detail

    async def test_multi_get_excludes_deleted_by_default(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_get excludes deleted items by default."""
        co = test_content_optimization_with_page_contents
        pc_to_delete = co.page_contents[0]

        # Soft delete
        await crud_page_content.multi_delete(db_session, db_ids=[pc_to_delete.id])

        # Should fail because the ID is not found (deleted)
        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.multi_get(db_session, db_ids=[pc_to_delete.id])

        assert exc_info.value.status_code == 404

    async def test_multi_get_includes_deleted_when_flagged(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_get includes deleted items when include_deleted=True."""
        co = test_content_optimization_with_page_contents
        pc_to_delete = co.page_contents[0]

        # Soft delete
        await crud_page_content.multi_delete(db_session, db_ids=[pc_to_delete.id])

        # Should succeed with include_deleted=True
        results = await crud_page_content.multi_get(db_session, db_ids=[pc_to_delete.id], include_deleted=True)

        assert len(results) == 1
        assert results[0].id == pc_to_delete.id


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDUpdate:
    """Tests for PageContentCRUD.update() method."""

    async def test_update_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test successful update of PageContent fields."""
        co = test_content_optimization_with_page_contents
        pc = co.page_contents[0]
        original_position = pc.position

        update_data = PageContentUpdate(
            content="Updated content",
            type="heading",
            level=1,
        )

        updated = await crud_page_content.update(db_session, db_obj=pc, obj_in=update_data)

        assert updated.content == "Updated content"
        assert updated.type == "heading"
        assert updated.level == 1
        # Position should not change
        assert updated.position == original_position

    async def test_update_position_with_prev_next(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test update recalculates position with prev/next."""
        co = test_content_optimization_with_page_contents
        pc = co.page_contents[2]  # Middle item
        original_position = pc.position
        prev_pos = co.page_contents[0].position
        next_pos = co.page_contents[1].position

        update_data = PageContentUpdate(
            prev_position=prev_pos,
            next_position=next_pos,
        )

        updated = await crud_page_content.update(db_session, db_obj=pc, obj_in=update_data)

        assert updated.position != original_position
        assert updated.position > prev_pos
        assert updated.position < next_pos

    async def test_update_content_only(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test update only changes specified fields, position unchanged."""
        co = test_content_optimization_with_page_contents
        pc = co.page_contents[0]
        original_position = pc.position
        original_type = pc.type

        update_data = PageContentUpdate(content="New content only")

        updated = await crud_page_content.update(db_session, db_obj=pc, obj_in=update_data)

        assert updated.content == "New content only"
        assert updated.position == original_position
        assert updated.type == original_type


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDMultiUpdate:
    """Tests for PageContentCRUD.multi_update() method."""

    async def test_multi_update_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test successful update of all items."""
        co = test_content_optimization_with_page_contents
        pcs = co.page_contents[:3]

        updates = [PageContentReferencableUpdate(id=pc.id, content=f"Updated {i}") for i, pc in enumerate(pcs)]
        results = await crud_page_content.multi_update(db_session, db_objs=pcs, obj_ins=updates)

        assert len(results) == 3
        for i, r in enumerate(results):
            assert r.content == f"Updated {i}"

    async def test_multi_update_mismatched_lengths_fails(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_update fails with ValueError for mismatched lengths."""
        co = test_content_optimization_with_page_contents
        pcs = co.page_contents[:3]

        updates = [PageContentReferencableUpdate(id=pcs[0].id, content="Update 1")]  # Only 1 update for 3 objects

        with pytest.raises(ValueError) as exc_info:
            await crud_page_content.multi_update(db_session, db_objs=pcs, obj_ins=updates)

        assert "same length" in str(exc_info.value)

    async def test_multi_update_mismatched_ids_fails(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_update fails with ValueError for mismatched IDs."""
        co = test_content_optimization_with_page_contents
        pcs = co.page_contents[:2]

        updates = [
            PageContentReferencableUpdate(id=pcs[0].id, content="Update 1"),
            PageContentReferencableUpdate(id=99999, content="Update 2"),  # Wrong ID
        ]

        with pytest.raises(ValueError) as exc_info:
            await crud_page_content.multi_update(db_session, db_objs=pcs, obj_ins=updates)

        assert "same IDs" in str(exc_info.value)


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDMultiDelete:
    """Tests for PageContentCRUD.multi_delete() method."""

    async def test_multi_delete_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_delete sets is_deleted=True for all items."""
        co = test_content_optimization_with_page_contents
        ids = [pc.id for pc in co.page_contents[:3]]

        await crud_page_content.multi_delete(db_session, db_ids=ids)

        # Verify deletion by trying to get them
        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.multi_get(db_session, db_ids=ids)

        assert exc_info.value.status_code == 404

    async def test_multi_delete_partial_not_found_fails(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_delete fails with HTTPException 404 if any ID not found, and rolls back."""
        co = test_content_optimization_with_page_contents
        valid_id = co.page_contents[0].id
        ids = [valid_id, 0]

        with pytest.raises(HTTPException) as exc_info:
            async with db_session.begin_nested() as transaction:
                await crud_page_content.multi_delete(transaction, db_ids=ids)

        assert exc_info.value.status_code == 404

        # Verify rollback - original item should still exist
        results = await crud_page_content.multi_get(db_session, db_ids=[valid_id])
        assert len(results) == 1
        assert results[0].id == valid_id

    async def test_multi_delete_sets_updated_at(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_delete updates the updated_at timestamp."""
        co = test_content_optimization_with_page_contents
        pc = co.page_contents[0]
        original_updated_at = pc.updated_at
        pc_id = pc.id

        await crud_page_content.multi_delete(db_session, db_ids=[pc_id])

        # Get the deleted item with include_deleted
        results = await crud_page_content.multi_get(db_session, db_ids=[pc_id], include_deleted=True)

        assert results[0].updated_at >= original_updated_at


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDRestore:
    """Tests for PageContentCRUD.restore() method."""

    async def test_restore_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test restore sets is_deleted=False."""
        co = test_content_optimization_with_page_contents
        pc_id = co.page_contents[0].id

        # Delete first
        await crud_page_content.multi_delete(db_session, db_ids=[pc_id])

        # Restore
        restored = await crud_page_content.restore(db_session, db_id=pc_id)

        assert restored.is_deleted is False

    async def test_restore_nonexistent_fails(
        self,
        db_session: AsyncSession,
    ):
        """Test restore fails with HTTPException 404 for non-existent ID."""
        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.restore(db_session, db_id=99999)

        assert exc_info.value.status_code == 404
        assert "PageContent not found" in exc_info.value.detail

    async def test_restore_not_deleted_fails(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test restore fails with HTTPException 400 for non-deleted item."""
        co = test_content_optimization_with_page_contents
        pc_id = co.page_contents[0].id

        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.restore(db_session, db_id=pc_id)

        assert exc_info.value.status_code == 400
        assert "is not deleted" in exc_info.value.detail


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDMultiRestore:
    """Tests for PageContentCRUD.multi_restore() method."""

    async def test_multi_restore_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_restore restores all items."""
        co = test_content_optimization_with_page_contents
        ids = [pc.id for pc in co.page_contents[:3]]

        # Delete first
        await crud_page_content.multi_delete(db_session, db_ids=ids)

        # Restore
        restored = await crud_page_content.multi_restore(db_session, db_ids=ids)

        assert len(restored) == 3
        assert all(r.is_deleted is False for r in restored)

    async def test_multi_restore_partial_not_found_fails(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test multi_restore fails with HTTPException 404 if any ID not found."""
        co = test_content_optimization_with_page_contents
        pc_id = co.page_contents[0].id

        # Delete first
        await crud_page_content.multi_delete(db_session, db_ids=[pc_id])

        # Try to restore with invalid ID
        with pytest.raises(HTTPException) as exc_info:
            await crud_page_content.multi_restore(db_session, db_ids=[pc_id, 99999])

        assert exc_info.value.status_code == 404


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDGetAboveBelow:
    """Tests for PageContentCRUD.get_above_below() method."""

    async def test_get_above_below_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_above_below returns correct neighbors."""
        co = test_content_optimization_with_page_contents
        middle_pc = co.page_contents[2]  # Middle item

        above, below = await crud_page_content.get_above_below(db_session, db_obj=middle_pc, n=1)

        assert len(above) == 1
        assert len(below) == 1
        # Above should have smaller position
        assert above[0].position < middle_pc.position
        # Below should have larger position
        assert below[0].position > middle_pc.position

    async def test_get_above_below_at_start(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_above_below at start returns empty above and items below."""
        co = test_content_optimization_with_page_contents
        first_pc = co.page_contents[0]

        above, below = await crud_page_content.get_above_below(db_session, db_obj=first_pc, n=1)

        assert len(above) == 0
        assert len(below) == 1

    async def test_get_above_below_at_end(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_above_below at end returns items above and empty below."""
        co = test_content_optimization_with_page_contents
        last_pc = co.page_contents[-1]

        above, below = await crud_page_content.get_above_below(db_session, db_obj=last_pc, n=1)

        assert len(above) == 1
        assert len(below) == 0

    async def test_get_above_below_n_parameter(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_above_below returns n items each direction."""
        co = test_content_optimization_with_page_contents
        middle_pc = co.page_contents[2]

        above, below = await crud_page_content.get_above_below(db_session, db_obj=middle_pc, n=2)

        assert len(above) == 2
        assert len(below) == 2

    async def test_get_above_below_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_above_below excludes deleted items."""
        co = test_content_optimization_with_page_contents
        middle_pc = co.page_contents[2]
        above_pc = co.page_contents[1]

        # Delete the item above
        await crud_page_content.multi_delete(db_session, db_ids=[above_pc.id])
        await db_session.refresh(middle_pc)

        above, _ = await crud_page_content.get_above_below(db_session, db_obj=middle_pc, n=1)

        # Should skip deleted item
        assert all(a.id != above_pc.id for a in above)


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDGetAboveBelowByPosition:
    """Tests for PageContentCRUD.get_above_below_by_position() method."""

    async def test_get_above_below_by_position_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_above_below_by_position returns correct neighbors."""
        co = test_content_optimization_with_page_contents
        prev_pos = co.page_contents[1].position
        next_pos = co.page_contents[3].position

        above, below = await crud_page_content.get_above_below_by_position(
            db_session,
            document_id=co.id,
            prev_position=prev_pos,
            next_position=next_pos,
            n=1,
        )

        assert len(above) == 1
        assert len(below) == 1
        assert above[0].position <= prev_pos
        assert below[0].position >= next_pos

    async def test_get_above_below_by_position_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_above_below_by_position excludes deleted items."""
        co = test_content_optimization_with_page_contents
        pc_to_delete = co.page_contents[1]
        prev_pos = pc_to_delete.position
        next_pos = co.page_contents[3].position

        # Delete the item
        await crud_page_content.multi_delete(db_session, db_ids=[pc_to_delete.id])

        above, below = await crud_page_content.get_above_below_by_position(
            db_session,
            document_id=co.id,
            prev_position=prev_pos,
            next_position=next_pos,
            n=2,
        )

        # Deleted item should not be in results
        assert all(a.id != pc_to_delete.id for a in above)
        assert all(b.id != pc_to_delete.id for b in below)


@pytest.mark.asyncio
@pytest.mark.crud
class TestPageContentCRUDGetByDocument:
    """Tests for PageContentCRUD.get_by_document() method."""

    async def test_get_by_document_success(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_by_document returns all items for document."""
        co = test_content_optimization_with_page_contents

        results = await crud_page_content.get_by_document(db_session, document_id=co.id)

        assert len(results) == 5

    async def test_get_by_document_ordered_by_position(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_by_document returns items ordered by position ascending."""
        co = test_content_optimization_with_page_contents

        results = await crud_page_content.get_by_document(db_session, document_id=co.id)

        positions = [r.position for r in results]
        assert positions == sorted(positions)

    async def test_get_by_document_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_by_document excludes deleted items."""
        co = test_content_optimization_with_page_contents
        pc_to_delete = co.page_contents[0]

        # Delete one item
        await crud_page_content.multi_delete(db_session, db_ids=[pc_to_delete.id])

        results = await crud_page_content.get_by_document(db_session, document_id=co.id)

        assert len(results) == 4
        assert all(r.id != pc_to_delete.id for r in results)

    async def test_get_by_document_pagination(
        self,
        db_session: AsyncSession,
        test_content_optimization_with_page_contents,
    ):
        """Test get_by_document skip/limit work correctly."""
        co = test_content_optimization_with_page_contents

        results = await crud_page_content.get_by_document(db_session, document_id=co.id, skip=1, limit=2)

        assert len(results) == 2
