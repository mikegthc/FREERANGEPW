"""Tests for update_brief_metadata function.

Tests cover:
- Successful metadata updates with various scenarios
- Document not found handling
- Protocol validation (HasAnalysisMetadata)
- Keyword scoring weights validation and normalization
- Metadata merge behavior
- Exception handling
"""

from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.utils.task_helpers import update_brief_metadata
from src.app.models.seo import Brief, KeywordAnalysis
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories import BriefFactory


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateBriefMetadataSuccess:
    """Tests for successful metadata update scenarios."""

    async def test_updates_metadata_on_document_with_no_existing_metadata(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        mock_optimized_transaction,
    ) -> None:
        """Update metadata on document with None analysis_metadata returns True."""
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            analysis_metadata=None,
            focus_keyword="test keyword",
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        new_metadata = {"task_status": "completed", "task_count": 42}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=new_metadata,
            )

        assert result is True
        await db_session.refresh(brief)
        assert brief.analysis_metadata == {
            "task_status": "completed",
            "task_count": 42,
        }

    async def test_merges_metadata_with_existing_dict_metadata(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Merge new metadata with existing dict metadata preserves and adds keys."""
        brief = test_brief_with_analysis_metadata
        new_metadata = {"new_key": "new_value", "another_key": 42}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=new_metadata,
            )

        assert result is True
        await db_session.refresh(brief)
        assert brief.analysis_metadata == {
            "tracked_page_rank": 5,
            "new_key": "new_value",
            "another_key": 42,
        }

    async def test_normalizes_valid_keyword_scoring_weights(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Normalizes keyword_scoring_weights so they sum to 1.0."""
        brief = test_brief_with_analysis_metadata
        metadata = {
            "keyword_scoring_weights": [2.0, 2.0, 2.0, 2.0, 2.0],
        }

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=metadata,
            )

        assert result is True
        await db_session.refresh(brief)

        assert brief.analysis_metadata is not None

        weights = brief.analysis_metadata["keyword_scoring_weights"]
        assert weights == [0.2, 0.2, 0.2, 0.2, 0.2]
        assert sum(weights) == pytest.approx(1.0, rel=1e-9)

    async def test_partial_update_preserves_unspecified_keys(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        mock_optimized_transaction,
    ) -> None:
        """Partial metadata update preserves existing keys not specified."""
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            analysis_metadata={"existing_key": "existing_value", "count": 10},
            focus_keyword="test keyword",
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        new_metadata = {"new_key": "new_value"}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=new_metadata,
            )

        assert result is True
        await db_session.refresh(brief)
        assert brief.analysis_metadata == {
            "existing_key": "existing_value",
            "count": 10,
            "new_key": "new_value",
        }


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateBriefMetadataDocumentNotFound:
    """Tests for document not found scenarios."""

    async def test_returns_false_when_document_not_found(
        self,
        db_session: AsyncSession,
        mock_optimized_transaction,
    ) -> None:
        """Returns False when document_id doesn't exist."""
        non_existent_id = 99999
        metadata = {"key": "value"}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=non_existent_id,
                metadata=metadata,
            )

        assert result is False


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateBriefMetadataProtocolValidation:
    """Tests for HasAnalysisMetadata protocol validation."""

    async def test_succeeds_with_brief_document_type(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Brief document type supports HasAnalysisMetadata protocol."""
        brief = test_brief_with_analysis_metadata
        metadata = {"new_key": "value"}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=metadata,
            )

        assert result is True

    async def test_succeeds_with_keyword_analysis_document_type(
        self,
        db_session: AsyncSession,
        test_keyword_analysis_with_metadata: KeywordAnalysis,
        mock_optimized_transaction,
    ) -> None:
        """KeywordAnalysis document type supports HasAnalysisMetadata protocol."""
        keyword_analysis = test_keyword_analysis_with_metadata
        metadata = {"new_key": "value"}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=keyword_analysis.id,
                metadata=metadata,
            )

        assert result is True
        await db_session.refresh(keyword_analysis)
        assert keyword_analysis.analysis_metadata == {
            "tracked_page_rank": 5,
            "new_key": "value",
        }


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateBriefMetadataKeywordScoringWeights:
    """Tests for keyword_scoring_weights validation and normalization."""

    async def test_returns_false_when_weights_length_incorrect(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns False when keyword_scoring_weights has wrong number of elements."""
        brief = test_brief_with_analysis_metadata
        metadata_with_wrong_weights = {
            "keyword_scoring_weights": [0.5, 0.3, 0.2],
        }

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=metadata_with_wrong_weights,
            )

        assert result is False

    async def test_normalizes_weights_to_sum_to_one(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Normalizes keyword_scoring_weights so they sum to 1.0."""
        brief = test_brief_with_analysis_metadata
        metadata = {
            "keyword_scoring_weights": [2.0, 2.0, 2.0, 2.0, 2.0],
        }

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=metadata,
            )

        assert result is True
        await db_session.refresh(brief)

        assert brief.analysis_metadata is not None

        weights = brief.analysis_metadata["keyword_scoring_weights"]
        assert weights == [0.2, 0.2, 0.2, 0.2, 0.2]
        assert sum(weights) == pytest.approx(1.0, rel=1e-9)

    async def test_preserves_proportions_after_normalization(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Normalizes weights preserving original proportions."""
        brief = test_brief_with_analysis_metadata
        metadata = {
            "keyword_scoring_weights": [1.0, 2.0, 3.0, 4.0, 5.0],
        }

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=metadata,
            )

        assert result is True
        await db_session.refresh(brief)

        assert brief.analysis_metadata is not None

        weights = brief.analysis_metadata["keyword_scoring_weights"]
        total = sum([1.0, 2.0, 3.0, 4.0, 5.0])
        expected = [1.0 / total, 2.0 / total, 3.0 / total, 4.0 / total, 5.0 / total]
        for actual, exp in zip(weights, expected):
            assert actual == pytest.approx(exp, rel=1e-9)
        assert sum(weights) == pytest.approx(1.0, rel=1e-9)

    @pytest.mark.parametrize(
        ("weights", "expected_result"),
        [
            ([0.1, 0.2, 0.3], False),
            ([0.1, 0.2, 0.3, 0.4], False),
            ([0.1, 0.2, 0.3, 0.4, 0.5], True),
            ([0.1, 0.2, 0.3, 0.4, 0.5, 0.6], False),
            ([], False),
        ],
        ids=[
            "three_elements_returns_false",
            "four_elements_returns_false",
            "five_elements_returns_true",
            "six_elements_returns_false",
            "empty_list_returns_false",
        ],
    )
    async def test_keyword_scoring_weights_length_validation(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        mock_optimized_transaction,
        weights: list[float],
        expected_result: bool,
    ) -> None:
        """Validates keyword_scoring_weights must have exactly 5 elements."""
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            analysis_metadata={"existing": "value"},
            focus_keyword="test keyword",
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        metadata = {"keyword_scoring_weights": weights}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=metadata,
            )

        assert result is expected_result


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateBriefMetadataEdgeCases:
    """Tests for edge cases and boundary conditions."""

    async def test_empty_metadata_dict_succeeds(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Empty metadata dict succeeds and preserves existing metadata."""
        brief = test_brief_with_analysis_metadata

        assert brief.analysis_metadata is not None

        original_metadata = brief.analysis_metadata.copy()
        empty_metadata: dict[str, Any] = {}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=empty_metadata,
            )

        assert result is True
        await db_session.refresh(brief)
        assert brief.analysis_metadata == original_metadata

    async def test_overwriting_existing_keys(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_optimized_transaction,
    ) -> None:
        """New metadata values overwrite existing keys."""
        brief = test_brief_with_analysis_metadata
        new_metadata = {"tracked_page_rank": 10, "new_key": "added"}

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=new_metadata,
            )

        assert result is True
        await db_session.refresh(brief)
        assert brief.analysis_metadata == {
            "tracked_page_rank": 10,
            "new_key": "added",
        }


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateBriefMetadataExceptionHandling:
    """Tests for exception handling during database operations."""

    async def test_returns_false_on_database_exception(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
    ) -> None:
        """Returns False when database exception occurs."""
        brief = test_brief_with_analysis_metadata
        metadata = {"key": "value"}

        @asynccontextmanager
        async def mock_transaction_with_error():
            raise Exception("Database connection error")
            yield

        with patch(
            "src.app.core.utils.task_helpers.optimized_transaction_pattern",
            mock_transaction_with_error,
        ):
            result = await update_brief_metadata(
                document_id=brief.id,
                metadata=metadata,
            )

        assert result is False
