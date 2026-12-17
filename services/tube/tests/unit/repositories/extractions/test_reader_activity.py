import pytest

from tube.repositories.extractions import ReaderActivity


@pytest.mark.parametrize(
    ("last_error", "message"),
    [
        ('{"name": "RuntimeError", "message": "max_tokens reached", "stack": "..."}', "max_tokens reached"),
        ("the answer does not fit the JSON fields", "the answer does not fit the JSON fields"),
        ('["not", "a", "dict"]', '["not", "a", "dict"]'),
        (None, None),
    ],
)
def test_last_error_message_is_windmills_message_or_the_error_as_stored(
    last_error: str | None, message: str | None
) -> None:
    reader_activity = ReaderActivity(
        provider="local",
        model="qwen",
        processed=0,
        failed=1,
        last_processed_at=None,
        last_failed_at=None,
        last_error=last_error,
        readings=[],
    )
    assert reader_activity.last_error_message == message
