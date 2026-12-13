from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tube.api.routers import companies, pages, videos
from tube.clients.llm import InsightDraft
from tube.enums import ExtractionStatus
from tube.repositories.extractions import ExtractionRecord, MentionRecord, Producer
from tube.repositories.videos import VideoRecord
from tube.services.extractions import InsightChecker
from tube.services.videos import TranscriptMissingError, VideoInsight, VideoNotFoundError, VideoService


class FakeVideoService:
    def __init__(self, video_insights: list[VideoInsight], raises: Exception | None = None) -> None:
        self.video_insights = video_insights
        self.raises = raises

    async def list_recent(self, limit: int) -> list[VideoInsight]:
        return self.video_insights[:limit]

    async def reread(self, video_id: str) -> VideoInsight:
        if self.raises:
            raise self.raises
        return self.video_insights[0]

    async def list_mentions(self, company_key: str) -> list[MentionRecord]:
        return [
            MentionRecord(
                video_id=video.id,
                video_title=video.title,
                creator_name=video.creator_name,
                published_at=video.published_at,
                company=company,
            )
            for video in self.video_insights
            if video.extraction and video.extraction.insight
            for company in video.extraction.insight.companies
            if company.key == company_key
        ]


@pytest.fixture
def video_insight(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord], producer: Producer
) -> VideoInsight:
    video_record = build_video_record()
    checked_insight = InsightChecker().check(insight_draft, video_record.transcript or [])
    return VideoInsight(
        id=video_record.id,
        title=video_record.title,
        creator_name=video_record.creator_name,
        published_at=video_record.published_at,
        has_transcript=True,
        is_outdated=True,
        extraction=ExtractionRecord(
            id=1,
            video_id=video_record.id,
            created_at=datetime.now(UTC),
            status=ExtractionStatus.DONE,
            producer=producer,
            model_returned="claude-real",
            error=None,
            **checked_insight.model_dump(),
        ),
    )


def build_client(fake_video_service: FakeVideoService) -> TestClient:
    video_service = cast(VideoService, fake_video_service)
    app = FastAPI()
    app.include_router(videos.build_router(video_service), prefix="/api")
    app.include_router(companies.build_router(video_service), prefix="/api")
    app.include_router(pages.build_router(video_service))
    return TestClient(app)


def test_page_shows_company_source_and_version(video_insight: VideoInsight) -> None:
    page = build_client(FakeVideoService([video_insight])).get("/").text
    assert "/companies/SNT.WA" in page
    assert "watch?v=video1&amp;t=10s" in page
    assert "claude-real, commit abcdef1" in page
    assert "outdated, rerun?" in page
    assert "Title &lt;b&gt;bold&lt;/b&gt;" in page


def test_company_page(video_insight: VideoInsight) -> None:
    client = build_client(FakeVideoService([video_insight]))
    assert "Bought more." in client.get("/companies/SNT.WA").text
    assert client.get("/companies/NONE").status_code == 404
    assert client.get("/api/companies/SNT.WA/mentions").json()[0]["company"]["name"] == "Synektik"


def test_reread_needs_the_header(video_insight: VideoInsight) -> None:
    client = build_client(FakeVideoService([video_insight]))
    assert client.post("/api/videos/video1/extractions").status_code == 422
    assert client.post("/api/videos/video1/extractions", headers={"X-Tube-Action": "reread"}).status_code == 200


@pytest.mark.parametrize(("error", "status"), [(VideoNotFoundError(), 404), (TranscriptMissingError(), 409)])
def test_reread_errors(error: Exception, status: int) -> None:
    client = build_client(FakeVideoService([], raises=error))
    assert client.post("/api/videos/video1/extractions", headers={"X-Tube-Action": "reread"}).status_code == status
