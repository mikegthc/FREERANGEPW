"""Tests for ProjectCRUD operations.

This module tests the Project repository layer including:
- Inherited BaseCRUD methods (get, get_multi, create, update, delete, exists, count)
- ProjectCRUD-specific methods (get_document_histograms, delete with document orphaning)
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.project import crud_projects
from src.app.models.enums import DocumentType
from src.app.models.seo import Project
from src.app.models.tenant import Tenant
from src.app.models.user import User
from src.app.schemas.project import ProjectCreateDB, ProjectUpdate
from tests.factories.seo import BriefFactory, ContentOptimizationFactory, ProjectFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestProjectCRUD:
    """Test ProjectCRUD operations."""

    # -------------------------------------------------------------------------
    # Inherited BaseCRUD Methods
    # -------------------------------------------------------------------------

    async def test_create_project_success(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test successful project creation via CRUD."""
        project_data = ProjectCreateDB(
            title="Test Project",
            description="A test project for organizing documents",
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )

        project = await crud_projects.create(db_session, obj_in=project_data)

        assert project is not None
        assert project.id is not None
        assert project.title == "Test Project"
        assert project.description == "A test project for organizing documents"
        assert project.tenant_id == test_tenant.id

    async def test_get_project_by_id(
        self,
        db_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Test retrieving a project by ID."""
        retrieved = await crud_projects.get(db_session, id=test_project.id)

        assert retrieved is not None
        assert retrieved.id == test_project.id
        assert retrieved.title == test_project.title

    async def test_get_nonexistent_project_returns_none(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that getting a non-existent project returns None."""
        result = await crud_projects.get(db_session, id=99999)

        assert result is None

    async def test_get_soft_deleted_project_excluded(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that soft-deleted projects are excluded by default."""
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="To Be Deleted",
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Soft delete the project
        await crud_projects.delete(db_session, id=project.id)

        # Should not find it by default
        result = await crud_projects.get(db_session, id=project.id)
        assert result is None

    async def test_get_soft_deleted_project_included(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that soft-deleted projects can be included with flag."""
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="To Be Deleted",
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Soft delete the project
        await crud_projects.delete(db_session, id=project.id)

        # Should find it with include_deleted=True
        result = await crud_projects.get(
            db_session, id=project.id, include_deleted=True
        )
        assert result is not None
        assert result.id == project.id
        assert result.is_deleted is True

    async def test_get_multi_pagination(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test get_multi with skip/limit pagination."""
        # Create 5 projects
        for i in range(5):
            project = ProjectFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Project {i}",
            )
            db_session.add(project)
        await db_session.commit()

        # Get with pagination
        result = await crud_projects.get_multi(db_session, skip=2, limit=2)

        assert len(result) == 2

    async def test_get_multi_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that get_multi excludes soft-deleted projects."""
        # Create 3 projects
        projects = []
        for i in range(3):
            project = ProjectFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Project {i}",
            )
            db_session.add(project)
            projects.append(project)
        await db_session.commit()
        for p in projects:
            await db_session.refresh(p)

        # Soft delete one project
        await crud_projects.delete(db_session, id=projects[0].id)

        # Get all projects - should exclude deleted
        result = await crud_projects.get_multi(db_session)

        # Check deleted project is not in result
        result_ids = [r.id for r in result]
        assert projects[0].id not in result_ids

    async def test_update_project(
        self,
        db_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Test updating a project with Pydantic schema."""
        update_data = ProjectUpdate(title="Updated Title")

        updated = await crud_projects.update(
            db_session, db_obj=test_project, obj_in=update_data
        )

        assert updated.title == "Updated Title"
        assert updated.id == test_project.id

    async def test_update_project_with_dict(
        self,
        db_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Test updating a project with dict input."""
        update_data = {"title": "Dict Updated Title", "description": "New description"}

        updated = await crud_projects.update(
            db_session, db_obj=test_project, obj_in=update_data
        )

        assert updated.title == "Dict Updated Title"
        assert updated.description == "New description"
        assert updated.id == test_project.id

    async def test_soft_delete_project(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test soft deleting a project sets is_deleted=True."""
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="To Delete",
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        await crud_projects.delete(db_session, id=project.id)

        # Refresh to get updated state
        await db_session.refresh(project)
        assert project.is_deleted is True

    async def test_hard_delete_project(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test hard deleting a project removes it from database."""
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="To Hard Delete",
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)
        project_id = project.id

        await crud_projects.delete(db_session, id=project_id, hard_delete=True)

        # Should not find even with include_deleted
        result = await crud_projects.get(
            db_session, id=project_id, include_deleted=True
        )
        assert result is None

    async def test_exists_true(
        self,
        db_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Test exists returns True for existing project."""
        result = await crud_projects.exists(db_session, id=test_project.id)

        assert result is True

    async def test_exists_false(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test exists returns False for nonexistent project."""
        result = await crud_projects.exists(db_session, id=99999)

        assert result is False

    async def test_count_projects(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test counting projects in table."""
        # Get initial count
        initial_count = await crud_projects.count(db_session)

        # Create 3 projects
        for i in range(3):
            project = ProjectFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Count Project {i}",
            )
            db_session.add(project)
        await db_session.commit()

        # Count should increase by 3
        new_count = await crud_projects.count(db_session)
        assert new_count == initial_count + 3

    # -------------------------------------------------------------------------
    # ProjectCRUD-Specific Methods
    # -------------------------------------------------------------------------

    async def test_get_document_histograms_empty_project_ids(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test get_document_histograms returns empty dict for empty project_ids list."""
        result = await crud_projects.get_document_histograms(db_session, [])

        assert result == {}

    async def test_get_document_histograms_no_documents(
        self,
        db_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Test get_document_histograms returns empty histogram for project without documents."""
        result = await crud_projects.get_document_histograms(
            db_session, [test_project.id]
        )

        # Project exists but has no documents, so no entry in histogram
        assert test_project.id not in result or result.get(test_project.id) == {}

    async def test_get_document_histograms_with_documents(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test get_document_histograms returns correct counts by document type."""
        # Create project
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Create 2 briefs and 1 content optimization linked to the project
        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        content_opt = ContentOptimizationFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        db_session.add_all([brief1, brief2, content_opt])
        await db_session.commit()

        # Get histogram
        result = await crud_projects.get_document_histograms(db_session, [project.id])

        assert project.id in result
        assert result[project.id][DocumentType.BRIEF] == 2
        assert result[project.id][DocumentType.CONTENT_OPTIMIZATION] == 1

    async def test_get_document_histograms_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test get_document_histograms excludes soft-deleted documents by default."""
        # Create project
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Create 2 briefs
        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        db_session.add_all([brief1, brief2])
        await db_session.commit()
        await db_session.refresh(brief1)

        # Soft delete one brief
        brief1.is_deleted = True
        await db_session.commit()

        # Get histogram - should only count non-deleted
        result = await crud_projects.get_document_histograms(db_session, [project.id])

        assert result[project.id][DocumentType.BRIEF] == 1

    async def test_get_document_histograms_includes_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test get_document_histograms includes soft-deleted documents with flag."""
        # Create project
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Create 2 briefs
        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        db_session.add_all([brief1, brief2])
        await db_session.commit()
        await db_session.refresh(brief1)

        # Soft delete one brief
        brief1.is_deleted = True
        await db_session.commit()

        # Get histogram with include_deleted=True
        result = await crud_projects.get_document_histograms(
            db_session, [project.id], include_deleted=True
        )

        assert result[project.id][DocumentType.BRIEF] == 2

    async def test_delete_orphans_documents(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that deleting a project orphans its documents (sets project_id to None)."""
        # Create project
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Create brief linked to the project
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Verify brief is linked to project
        assert brief.project_id == project.id

        # Delete the project
        await crud_projects.delete(db_session, id=project.id)

        # Verify document is orphaned
        await db_session.refresh(brief)
        assert brief.project_id is None
        assert brief.is_deleted is False  # Document should not be deleted

    async def test_delete_does_not_affect_deleted_documents(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that deleting a project does not orphan already soft-deleted documents."""
        # Create project
        project = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        # Create two briefs linked to the project
        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project,
        )
        db_session.add_all([brief1, brief2])
        await db_session.commit()
        await db_session.refresh(brief1)
        await db_session.refresh(brief2)

        # Soft delete brief1
        brief1.is_deleted = True
        await db_session.commit()

        # Delete the project
        await crud_projects.delete(db_session, id=project.id)

        # Refresh briefs
        await db_session.refresh(brief1)
        await db_session.refresh(brief2)

        # brief2 (non-deleted) should be orphaned
        assert brief2.project_id is None

        # brief1 (deleted) should still have project_id (not changed by delete)
        assert brief1.project_id == project.id

    async def test_get_document_histograms_multiple_projects(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test get_document_histograms with multiple projects."""
        # Create two projects
        project1 = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Project 1",
        )
        project2 = ProjectFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Project 2",
        )
        db_session.add_all([project1, project2])
        await db_session.commit()
        await db_session.refresh(project1)
        await db_session.refresh(project2)

        # Create documents for project1 (2 briefs)
        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project1,
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project1,
        )
        # Create documents for project2 (1 content optimization)
        content_opt = ContentOptimizationFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            project=project2,
        )
        db_session.add_all([brief1, brief2, content_opt])
        await db_session.commit()

        # Get histograms for both projects
        result = await crud_projects.get_document_histograms(
            db_session, [project1.id, project2.id]
        )

        assert project1.id in result
        assert project2.id in result
        assert result[project1.id][DocumentType.BRIEF] == 2
        assert result[project2.id][DocumentType.CONTENT_OPTIMIZATION] == 1
