"""Tests for CompetitorAnalysisCRUD and KeywordAnalysisCRUD operations.

This module tests the document analysis repository layer including create_with_user, update_by_id_with_user,
soft_delete_with_user, and inherited BaseCRUD methods.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.document_analysis import crud_competitor_analyses, crud_keyword_analyses
from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.competitor_analysis import CompetitorAnalysisCreate, CompetitorAnalysisUpdate
from src.app.schemas.keyword_analysis import KeywordAnalysisCreate, KeywordAnalysisUpdate
from tests.factories.seo import CompetitorAnalysisFactory, KeywordAnalysisFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestCompetitorAnalysisCRUD:
    """Test CompetitorAnalysisCRUD operations."""

    async def test_create_with_user_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test successful competitor analysis creation via create_with_user."""
        analysis_data = CompetitorAnalysisCreate(
            title="Test Competitor Analysis",
            description="A test competitor analysis",
            focus_keyword="test keyword",
            tenant_id=test_tenant.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        analysis = await crud_competitor_analyses.create_with_user(
            db_session, obj_in=analysis_data, user_id=test_user.id
        )

        assert analysis is not None
        assert analysis.id is not None
        assert analysis.title == "Test Competitor Analysis"
        assert analysis.focus_keyword == "test keyword"
        assert analysis.tenant_id == test_tenant.id
        assert analysis.created_by_id == test_user.id
        assert analysis.status == "draft"

    async def test_create_with_user_sets_default_status(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that create_with_user sets default status to 'draft'."""
        analysis_data = CompetitorAnalysisCreate(
            title="Test Analysis",
            focus_keyword="keyword",
            tenant_id=test_tenant.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        analysis = await crud_competitor_analyses.create_with_user(
            db_session, obj_in=analysis_data, user_id=test_user.id
        )

        assert analysis.status == "draft"

    async def test_create_with_user_preserves_custom_status(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that create_with_user preserves custom status if provided."""
        analysis_data = CompetitorAnalysisCreate(
            title="Test Analysis",
            focus_keyword="keyword",
            tenant_id=test_tenant.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
            status="processing",
        )

        analysis = await crud_competitor_analyses.create_with_user(
            db_session, obj_in=analysis_data, user_id=test_user.id
        )

        assert analysis.status == "processing"

    async def test_get_by_id(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test retrieving a competitor analysis by ID."""
        analysis = CompetitorAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        retrieved = await crud_competitor_analyses.get(db_session, id=analysis.id)

        assert retrieved is not None
        assert retrieved.id == analysis.id
        assert retrieved.title == analysis.title

    async def test_get_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
    ):
        """Test that getting a non-existent analysis returns None."""
        result = await crud_competitor_analyses.get(db_session, id=99999)

        assert result is None

    async def test_update_by_id_with_user_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a competitor analysis."""
        analysis = CompetitorAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Original Title",
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        update_data = CompetitorAnalysisUpdate(title="Updated Title")

        updated = await crud_competitor_analyses.update_by_id_with_user(
            db_session, id=analysis.id, obj_in=update_data, user_id=test_user.id
        )

        assert updated is not None
        assert updated.title == "Updated Title"
        assert updated.id == analysis.id
        assert updated.updated_by_id == test_user.id

    async def test_update_by_id_with_user_with_dict(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a competitor analysis with a dict instead of schema."""
        analysis = CompetitorAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            description="Original description",
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        update_data = {"description": "Updated description", "status": "completed"}

        updated = await crud_competitor_analyses.update_by_id_with_user(
            db_session, id=analysis.id, obj_in=update_data, user_id=test_user.id
        )

        assert updated is not None
        assert updated.description == "Updated description"
        assert updated.status == "completed"
        assert updated.updated_by_id == test_user.id

    async def test_update_by_id_with_user_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that updating a non-existent analysis returns None."""
        update_data = CompetitorAnalysisUpdate(title="New Title")

        result = await crud_competitor_analyses.update_by_id_with_user(
            db_session, id=99999, obj_in=update_data, user_id=test_user.id
        )

        assert result is None

    async def test_soft_delete_with_user_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test soft deleting a competitor analysis."""
        analysis = CompetitorAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        result = await crud_competitor_analyses.soft_delete_with_user(
            db_session, id=analysis.id, user_id=test_user.id
        )

        assert result is True

        # Refresh to get updated state
        await db_session.refresh(analysis)
        assert analysis.is_deleted is True
        assert analysis.updated_by_id == test_user.id

    async def test_soft_delete_with_user_nonexistent_returns_false(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that soft deleting a non-existent analysis returns False."""
        result = await crud_competitor_analyses.soft_delete_with_user(
            db_session, id=99999, user_id=test_user.id
        )

        assert result is False

    async def test_get_multi(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test listing multiple competitor analyses."""
        # Create multiple analyses
        for i in range(3):
            analysis = CompetitorAnalysisFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Analysis {i}",
            )
            db_session.add(analysis)
        await db_session.commit()

        analyses = await crud_competitor_analyses.get_multi(db_session)

        assert len(analyses) >= 3


@pytest.mark.asyncio
@pytest.mark.crud
class TestKeywordAnalysisCRUD:
    """Test KeywordAnalysisCRUD operations."""

    async def test_create_with_user_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test successful keyword analysis creation via create_with_user."""
        analysis_data = KeywordAnalysisCreate(
            title="Test Keyword Analysis",
            description="A test keyword analysis",
            focus_keyword="test keyword",
            tenant_id=test_tenant.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        analysis = await crud_keyword_analyses.create_with_user(
            db_session, obj_in=analysis_data, user_id=test_user.id
        )

        assert analysis is not None
        assert analysis.id is not None
        assert analysis.title == "Test Keyword Analysis"
        assert analysis.focus_keyword == "test keyword"
        assert analysis.tenant_id == test_tenant.id
        assert analysis.created_by_id == test_user.id
        assert analysis.status == "draft"

    async def test_create_with_user_sets_default_status(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that create_with_user sets default status to 'draft'."""
        analysis_data = KeywordAnalysisCreate(
            title="Test Analysis",
            focus_keyword="keyword",
            tenant_id=test_tenant.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        analysis = await crud_keyword_analyses.create_with_user(
            db_session, obj_in=analysis_data, user_id=test_user.id
        )

        assert analysis.status == "draft"

    async def test_create_with_user_preserves_custom_status(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that create_with_user preserves custom status if provided."""
        analysis_data = KeywordAnalysisCreate(
            title="Test Analysis",
            focus_keyword="keyword",
            tenant_id=test_tenant.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
            status="processing",
        )

        analysis = await crud_keyword_analyses.create_with_user(
            db_session, obj_in=analysis_data, user_id=test_user.id
        )

        assert analysis.status == "processing"

    async def test_get_by_id(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test retrieving a keyword analysis by ID."""
        analysis = KeywordAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        retrieved = await crud_keyword_analyses.get(db_session, id=analysis.id)

        assert retrieved is not None
        assert retrieved.id == analysis.id
        assert retrieved.title == analysis.title

    async def test_get_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
    ):
        """Test that getting a non-existent analysis returns None."""
        result = await crud_keyword_analyses.get(db_session, id=99999)

        assert result is None

    async def test_update_by_id_with_user_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a keyword analysis."""
        analysis = KeywordAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Original Title",
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        update_data = KeywordAnalysisUpdate(title="Updated Title")

        updated = await crud_keyword_analyses.update_by_id_with_user(
            db_session, id=analysis.id, obj_in=update_data, user_id=test_user.id
        )

        assert updated is not None
        assert updated.title == "Updated Title"
        assert updated.id == analysis.id
        assert updated.updated_by_id == test_user.id

    async def test_update_by_id_with_user_with_dict(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating a keyword analysis with a dict instead of schema."""
        analysis = KeywordAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            description="Original description",
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        update_data = {"description": "Updated description", "status": "completed"}

        updated = await crud_keyword_analyses.update_by_id_with_user(
            db_session, id=analysis.id, obj_in=update_data, user_id=test_user.id
        )

        assert updated is not None
        assert updated.description == "Updated description"
        assert updated.status == "completed"
        assert updated.updated_by_id == test_user.id

    async def test_update_by_id_with_user_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that updating a non-existent analysis returns None."""
        update_data = KeywordAnalysisUpdate(title="New Title")

        result = await crud_keyword_analyses.update_by_id_with_user(
            db_session, id=99999, obj_in=update_data, user_id=test_user.id
        )

        assert result is None

    async def test_soft_delete_with_user_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test soft deleting a keyword analysis."""
        analysis = KeywordAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        result = await crud_keyword_analyses.soft_delete_with_user(
            db_session, id=analysis.id, user_id=test_user.id
        )

        assert result is True

        # Refresh to get updated state
        await db_session.refresh(analysis)
        assert analysis.is_deleted is True
        assert analysis.updated_by_id == test_user.id

    async def test_soft_delete_with_user_nonexistent_returns_false(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that soft deleting a non-existent analysis returns False."""
        result = await crud_keyword_analyses.soft_delete_with_user(
            db_session, id=99999, user_id=test_user.id
        )

        assert result is False

    async def test_get_multi(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test listing multiple keyword analyses."""
        # Create multiple analyses
        for i in range(3):
            analysis = KeywordAnalysisFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Analysis {i}",
            )
            db_session.add(analysis)
        await db_session.commit()

        analyses = await crud_keyword_analyses.get_multi(db_session)

        assert len(analyses) >= 3

    async def test_create_with_analysis_metadata(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test creating keyword analysis with custom analysis_metadata."""
        metadata = {"custom_field": "custom_value", "settings": {"option1": True}}
        analysis_data = KeywordAnalysisCreate(
            title="Test Analysis with Metadata",
            focus_keyword="keyword",
            tenant_id=test_tenant.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
            analysis_metadata=metadata,
        )

        analysis = await crud_keyword_analyses.create_with_user(
            db_session, obj_in=analysis_data, user_id=test_user.id
        )

        assert analysis.analysis_metadata == metadata

    async def test_update_analysis_metadata(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating keyword analysis metadata."""
        analysis = KeywordAnalysisFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            analysis_metadata={"original": "value"},
        )
        db_session.add(analysis)
        await db_session.commit()
        await db_session.refresh(analysis)

        new_metadata = {"updated": "metadata", "count": 42}
        update_data = KeywordAnalysisUpdate(analysis_metadata=new_metadata)

        updated = await crud_keyword_analyses.update_by_id_with_user(
            db_session, id=analysis.id, obj_in=update_data, user_id=test_user.id
        )

        assert updated is not None
        assert updated.analysis_metadata == new_metadata
