from datetime import UTC, datetime, timedelta

import pytest

from tube.api.routers.pages.ago import ago


@pytest.mark.parametrize(
    ("before", "said"),
    [
        (timedelta(seconds=20), "just now"),
        (timedelta(minutes=12), "12 min ago"),
        (timedelta(hours=5), "5 h ago"),
        (timedelta(hours=47), "47 h ago"),
        (timedelta(days=3), "3 days ago"),
    ],
)
def test_ago_says_it_as_a_person_would(before: timedelta, said: str) -> None:
    assert ago(datetime.now(UTC) - before) == said
