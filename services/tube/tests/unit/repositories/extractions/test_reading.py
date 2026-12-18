from datetime import UTC, datetime

from tube.enums import ExtractionStatus
from tube.repositories.extractions import Reading


def test_error_message_is_windmills_message_and_none_for_a_reading_that_worked() -> None:
    failed = Reading(
        video_id="v1",
        title="Too long",
        status=ExtractionStatus.FAILED,
        read_at=datetime(2026, 12, 17, tzinfo=UTC),
        duration_ms=None,
        error='{"name": "RuntimeError", "message": "max_tokens reached"}',
        read_again_at=None,
    )
    assert failed.error_message == "max_tokens reached"
    assert failed.model_copy(update={"status": ExtractionStatus.DONE, "error": None}).error_message is None
