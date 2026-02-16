"""Tests for StaleJobRecovery class."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from freezegun import freeze_time

from src.app.services.processing_status_service import (
    StaleJobRecovery,
    check_and_recover_stale_job,
)


class TestStaleJobRecoveryInit:
    """Tests for StaleJobRecovery initialization."""

    def test_init_sets_document(self) -> None:
        """Document is stored on instance."""
        mock_document = MagicMock()
        mock_document.id = 42

        recovery = StaleJobRecovery(document=mock_document)

        assert recovery.document is mock_document

    def test_stale_threshold_is_one_hour(self) -> None:
        """STALE_THRESHOLD class constant is 1 hour."""
        assert StaleJobRecovery.STALE_THRESHOLD == timedelta(hours=1)

    def test_in_progress_statuses_contains_expected_values(self) -> None:
        """IN_PROGRESS_STATUSES contains all processing status strings."""
        assert StaleJobRecovery.IN_PROGRESS_STATUSES == (
            "in_progress",
            "processing",
            "running",
        )


class TestGetDocumentUpdatedAt:
    """Tests for StaleJobRecovery._get_document_updated_at method."""

    def test_returns_document_updated_at_when_present(self) -> None:
        """Returns document's updated_at datetime when it exists."""
        expected_time = datetime(2024, 6, 15, 10, 30, 0, tzinfo=UTC)
        mock_document = MagicMock()
        mock_document.updated_at = expected_time

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_document_updated_at()

        assert result == datetime(2024, 6, 15, 10, 30, 0, tzinfo=UTC)

    def test_returns_epoch_when_updated_at_is_none(self) -> None:
        """Returns Unix epoch (1970-01-01) when document.updated_at is None."""
        mock_document = MagicMock()
        mock_document.updated_at = None

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_document_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)


class TestGetAnalysisUpdatedAt:
    """Tests for StaleJobRecovery._get_analysis_updated_at method."""

    def test_returns_epoch_when_document_lacks_analysis_metadata_attribute(self) -> None:
        """Returns epoch when document doesn't have analysis_metadata attribute."""
        # Regular object without analysis_metadata attribute
        mock_document = object()

        recovery = StaleJobRecovery(document=mock_document)  # type: ignore[arg-type]
        result = recovery._get_analysis_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)

    def test_returns_epoch_when_analysis_metadata_is_none(self) -> None:
        """Returns epoch when document.analysis_metadata is None."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = None

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)

    def test_returns_epoch_when_processing_progress_missing(self) -> None:
        """Returns epoch when analysis_metadata has no processing_progress key."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = {"other_key": "value"}

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)

    def test_returns_epoch_when_updated_at_missing_from_progress(self) -> None:
        """Returns epoch when processing_progress lacks updated_at key."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = {
            "processing_progress": {"status": "processing"}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)

    def test_returns_epoch_when_updated_at_is_none(self) -> None:
        """Returns epoch when updated_at value is explicitly None."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": None}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)

    def test_returns_datetime_from_valid_timestamp(self) -> None:
        """Parses valid Unix timestamp string and returns UTC datetime."""
        # Unix timestamp for 2024-06-15 10:30:00 UTC
        timestamp = 1718444200.0
        mock_document = MagicMock()
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": str(timestamp)}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime.fromtimestamp(timestamp, UTC)

    def test_returns_datetime_from_numeric_timestamp(self) -> None:
        """Parses numeric Unix timestamp (float) and returns UTC datetime."""
        timestamp = 1718444200.0
        mock_document = MagicMock()
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": timestamp}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime.fromtimestamp(timestamp, UTC)

    def test_returns_epoch_when_timestamp_is_invalid_string(self) -> None:
        """Returns epoch when updated_at cannot be parsed as float."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": "not-a-number"}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)

    def test_returns_epoch_when_timestamp_is_non_numeric_type(self) -> None:
        """Returns epoch when updated_at is a non-convertible type."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": ["list", "value"]}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery._get_analysis_updated_at()

        assert result == datetime(1970, 1, 1, tzinfo=UTC)


class TestIsStale:
    """Tests for StaleJobRecovery.is_stale method."""

    @pytest.mark.parametrize(
        "status",
        [
            "draft",
            "completed",
            "failed",
            "pending",
            "cancelled",
            "unknown_status",
        ],
    )
    def test_returns_false_for_non_in_progress_status(self, status: str) -> None:
        """Returns False when status is not in IN_PROGRESS_STATUSES."""
        mock_document = MagicMock()
        mock_document.updated_at = datetime(1970, 1, 1, tzinfo=UTC)
        mock_document.analysis_metadata = None

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery.is_stale(current_status=status)

        assert result is False

    @pytest.mark.parametrize(
        "status",
        [
            "in_progress",
            "processing",
            "running",
        ],
    )
    def test_returns_true_when_in_progress_and_both_timestamps_stale(
        self, status: str
    ) -> None:
        """Returns True when in progress and both timestamps exceed threshold."""
        # Both timestamps are more than 1 hour old
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery.is_stale(current_status=status)

        assert result is True

    def test_returns_false_when_document_updated_recently(self) -> None:
        """Returns False when document.updated_at is within threshold."""
        recent_time = datetime.now(UTC) - timedelta(minutes=30)
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.updated_at = recent_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery.is_stale(current_status="processing")

        assert result is False

    def test_returns_false_when_analysis_updated_recently(self) -> None:
        """Returns False when analysis metadata updated_at is within threshold."""
        recent_time = datetime.now(UTC) - timedelta(minutes=30)
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": recent_time.timestamp()}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery.is_stale(current_status="processing")

        assert result is False

    def test_returns_false_when_both_timestamps_recent(self) -> None:
        """Returns False when both timestamps are within threshold."""
        recent_time = datetime.now(UTC) - timedelta(minutes=30)

        mock_document = MagicMock()
        mock_document.updated_at = recent_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": recent_time.timestamp()}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery.is_stale(current_status="in_progress")

        assert result is False

    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    def test_returns_false_when_timestamps_exactly_at_threshold(self) -> None:
        """Returns False when timestamps are exactly at the threshold boundary."""
        # Exactly at the 1 hour threshold - should NOT be considered stale
        threshold_time = datetime(2024, 6, 15, 11, 0, 0, tzinfo=UTC)

        mock_document = MagicMock()
        mock_document.updated_at = threshold_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": threshold_time.timestamp()}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery.is_stale(current_status="processing")

        # At exactly the threshold, document_age == STALE_THRESHOLD, not >
        assert result is False

    def test_returns_true_when_timestamps_just_past_threshold(self) -> None:
        """Returns True when timestamps are just past the threshold."""
        # Just past the 1 hour threshold
        past_threshold_time = datetime.now(UTC) - timedelta(hours=1, seconds=1)

        mock_document = MagicMock()
        mock_document.updated_at = past_threshold_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": past_threshold_time.timestamp()}
        }

        recovery = StaleJobRecovery(document=mock_document)
        result = recovery.is_stale(current_status="processing")

        assert result is True


class TestRetriggerIfStale:
    """Tests for StaleJobRecovery.retrigger_if_stale method."""

    @pytest.mark.asyncio
    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    async def test_returns_false_when_not_stale(self) -> None:
        """Returns False without triggering when job is not stale."""
        recent_time = datetime(2024, 6, 15, 11, 30, 0, tzinfo=UTC)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = recent_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": recent_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        recovery = StaleJobRecovery(document=mock_document)

        # No patching needed - process_brief is never called because is_stale returns False
        result = await recovery.retrigger_if_stale(
            current_status="processing",
            request=mock_request,
            db=mock_db,
        )

        assert result is False

    @pytest.mark.asyncio
    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    async def test_returns_false_for_non_in_progress_status(self) -> None:
        """Returns False without triggering for non-in-progress status."""
        stale_time = datetime(2024, 6, 15, 10, 0, 0, tzinfo=UTC)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        recovery = StaleJobRecovery(document=mock_document)

        # No patching needed - process_brief is never called because status is not in progress
        result = await recovery.retrigger_if_stale(
            current_status="completed",
            request=mock_request,
            db=mock_db,
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_returns_true_and_triggers_processing_when_stale(self) -> None:
        """Returns True and calls process_brief when job is stale."""
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        recovery = StaleJobRecovery(document=mock_document)

        with patch(
            "src.app.api.v1.seo.brief.process_brief", new_callable=AsyncMock
        ) as mock_process:
            result = await recovery.retrigger_if_stale(
                current_status="processing",
                request=mock_request,
                db=mock_db,
            )

        assert result is True
        mock_process.assert_called_once_with(
            42,
            request=mock_request,
            force=True,
            db=mock_db,
        )

    @pytest.mark.asyncio
    async def test_returns_false_when_process_brief_raises_exception(self) -> None:
        """Returns False when process_brief raises an exception."""
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        recovery = StaleJobRecovery(document=mock_document)

        with patch(
            "src.app.api.v1.seo.brief.process_brief", new_callable=AsyncMock
        ) as mock_process:
            mock_process.side_effect = RuntimeError("Processing failed")

            result = await recovery.retrigger_if_stale(
                current_status="in_progress",
                request=mock_request,
                db=mock_db,
            )

        assert result is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "status",
        [
            "in_progress",
            "processing",
            "running",
        ],
    )
    async def test_triggers_for_all_in_progress_statuses(self, status: str) -> None:
        """Triggers processing for all IN_PROGRESS_STATUSES values."""
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.id = 99
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        recovery = StaleJobRecovery(document=mock_document)

        with patch(
            "src.app.api.v1.seo.brief.process_brief", new_callable=AsyncMock
        ) as mock_process:
            result = await recovery.retrigger_if_stale(
                current_status=status,
                request=mock_request,
                db=mock_db,
            )

        assert result is True
        mock_process.assert_called_once()


class TestCheckAndRecoverStaleJob:
    """Tests for check_and_recover_stale_job convenience function."""

    @pytest.mark.asyncio
    async def test_returns_true_when_stale_and_recovery_succeeds(self) -> None:
        """Returns True when job is stale and process_brief succeeds."""
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        with patch(
            "src.app.api.v1.seo.brief.process_brief",
            new_callable=AsyncMock,
        ) as mock_process:
            result = await check_and_recover_stale_job(
                document=mock_document,
                current_status="processing",
                request=mock_request,
                db=mock_db,
            )

        assert result is True
        mock_process.assert_called_once_with(
            42,
            request=mock_request,
            force=True,
            db=mock_db,
        )

    @pytest.mark.asyncio
    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    async def test_returns_false_when_job_is_not_stale(self) -> None:
        """Returns False when job has been updated recently."""
        recent_time = datetime(2024, 6, 15, 11, 30, 0, tzinfo=UTC)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = recent_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": recent_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        result = await check_and_recover_stale_job(
            document=mock_document,
            current_status="processing",
            request=mock_request,
            db=mock_db,
        )

        assert result is False

    @pytest.mark.asyncio
    @freeze_time("2024-06-15 12:00:00", tz_offset=0)
    async def test_returns_false_for_non_in_progress_status(self) -> None:
        """Returns False when status is not in IN_PROGRESS_STATUSES."""
        stale_time = datetime(2024, 6, 15, 10, 0, 0, tzinfo=UTC)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        result = await check_and_recover_stale_job(
            document=mock_document,
            current_status="completed",
            request=mock_request,
            db=mock_db,
        )

        assert result is False

    @pytest.mark.asyncio
    async def test_returns_false_when_process_brief_raises_exception(self) -> None:
        """Returns False when process_brief raises an exception."""
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        with patch(
            "src.app.api.v1.seo.brief.process_brief",
            new_callable=AsyncMock,
        ) as mock_process:
            mock_process.side_effect = RuntimeError("Processing failed")

            result = await check_and_recover_stale_job(
                document=mock_document,
                current_status="in_progress",
                request=mock_request,
                db=mock_db,
            )

        assert result is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "status",
        [
            "in_progress",
            "processing",
            "running",
        ],
    )
    async def test_triggers_recovery_for_all_in_progress_statuses(
        self, status: str
    ) -> None:
        """Triggers recovery for all IN_PROGRESS_STATUSES values."""
        stale_time = datetime.now(UTC) - timedelta(hours=2)

        mock_document = MagicMock()
        mock_document.id = 99
        mock_document.updated_at = stale_time
        mock_document.analysis_metadata = {
            "processing_progress": {"updated_at": stale_time.timestamp()}
        }

        mock_request = MagicMock()
        mock_db = AsyncMock()

        with patch(
            "src.app.api.v1.seo.brief.process_brief",
            new_callable=AsyncMock,
        ) as mock_process:
            result = await check_and_recover_stale_job(
                document=mock_document,
                current_status=status,
                request=mock_request,
                db=mock_db,
            )

        assert result is True
        mock_process.assert_called_once_with(
            99,
            request=mock_request,
            force=True,
            db=mock_db,
        )
