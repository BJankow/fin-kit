from collections.abc import Callable

from tube.clients.llm import InsightDraft
from tube.repositories.videos import VideoRecord
from tube.services.extractions import InsightChecker


def test_check_keeps_only_what_has_a_source(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord]
) -> None:
    checked_insight = InsightChecker().check(insight_draft, build_video_record().transcript or [])

    insight = checked_insight.insight
    assert [company.name for company in insight.companies] == ["Synektik"]
    assert [quote.timestamp_s for quote in insight.companies[0].quotes] == [10]
    assert [(risk.text, risk.quote.timestamp_s) for risk in insight.companies[0].risks] == [("Supplier", 20)]
    assert [other_topic.topic for other_topic in insight.other_topics] == ["Interest rates"]
    assert checked_insight.quotes_total == 9
    assert len(checked_insight.rejected_quotes) == 5
