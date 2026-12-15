from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from tube.clients.llm import ExtractionConfig
from tube.enums import Action, Answer, Conviction, HoldingPeriod, Provider, Stance
from tube.repositories.extractions import Producer
from tube.repositories.videos import VideoRecord
from tube.schemas import CompanyDraft, InsightDraft, OtherTopicDraft, RiskDraft, TranscriptLine

real_quote = "5000 zł trafiło do Synektiku"
risk_quote = "odległym ryzykiem jest umowa z dostawcą"
topic_quote = "rynek wycenia trzy podwyżki stóp"
invented_quote = "kupiłem to za milion dolarów"


@pytest.fixture
def producer() -> Producer:
    return Producer(
        provider=Provider.CLAUDE,
        model_requested="claude-test",
        git_commit="abcdef1234",
        has_uncommitted_changes=False,
        fingerprint="current",
    )


@pytest.fixture
def build_video_record() -> Callable[..., VideoRecord]:
    return _build_video_record


def _build_video_record(video_id: str = "video1", *, with_transcript: bool = True) -> VideoRecord:
    transcript = [
        TranscriptLine(start_s=10, text=real_quote),
        TranscriptLine(start_s=20, text=risk_quote),
        TranscriptLine(start_s=30, text=topic_quote),
    ]
    return VideoRecord(
        id=video_id,
        title="Title <b>bold</b>",
        creator_name="Creator",
        published_at=datetime(2026, 11, 28, tzinfo=UTC),
        transcript=transcript if with_transcript else None,
    )


def _build_company_draft(name: str, ticker: str | None, quotes: list[str]) -> CompanyDraft:
    return CompanyDraft(
        name=name,
        ticker=ticker,
        quotes=quotes,
        key_points=["Signed contracts"],
        risks=[RiskDraft(quote=risk_quote, text="Supplier"), RiskDraft(quote=invented_quote, text="Invented risk")],
        owns_it=Answer.YES,
        paid_by_company=Answer.NO,
        action=Action.BUYING,
        holding_period=HoldingPeriod.NOT_STATED,
        summary="Bought more.",
        conviction=Conviction.STRONG,
        stance=Stance.BULLISH,
    )


@pytest.fixture
def insight_draft() -> InsightDraft:
    return InsightDraft(
        companies=[
            _build_company_draft("Synektik", "SNT.WA", [real_quote, invented_quote]),
            _build_company_draft("Invented", None, [invented_quote]),
        ],
        other_topics=[
            OtherTopicDraft(quote=topic_quote, topic="Interest rates", summary="Three rises."),
            OtherTopicDraft(quote=invented_quote, topic="Invented topic", summary="Nothing."),
        ],
        summary="About purchases.",
        watch_score_reason="Little beyond this.",
        watch_score=4,
    )


@pytest.fixture
def extraction_config() -> ExtractionConfig:
    """Not the tracked one: the tests must not depend on which model is chosen today."""
    return ExtractionConfig(
        provider=Provider.CLAUDE,
        model="model-test",
        effort="low",
        max_tokens=1000,
        summary_language="English",
        instructions="Read it.",
    )
