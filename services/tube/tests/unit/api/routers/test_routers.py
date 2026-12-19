from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tube.api.routers import channels, discoveries, pages, prices, processing, profiles, signals, videos
from tube.clients.lm_studio import ServerModel
from tube.clients.windmill import WindmillUnavailableError
from tube.clients.youtube import ChannelNotFoundError, YoutubeUnavailableError
from tube.enums import (
    Answer,
    CompanyOrder,
    Conviction,
    DiscoveryStep,
    ExtractionStatus,
    HoldingPeriod,
    JobState,
    Period,
    ProfileStatus,
    ReadingState,
    RiskFlag,
    Signal,
    Stance,
    WaitingScope,
)
from tube.repositories.company_profiles import CompanyProfile, CompanyProfileRecord, CompanyToProfile, ConfirmedSpelling
from tube.repositories.creators import CreatorRecord, CreatorSummary
from tube.repositories.extractions import (
    CompanyRecord,
    ExtractionRecord,
    MentionRecord,
    OpinionRecord,
    Producer,
    ReaderActivity,
    Reading,
    StanceCount,
    UnconfirmedCompany,
)
from tube.repositories.prices import DailyPrice
from tube.repositories.videos import VideoRecord
from tube.schemas import InsightDraft
from tube.services.channels import (
    ChannelNotFollowedError,
    ChannelService,
    DiscoveryPreview,
    DiscoveryProgress,
    DiscoveryReport,
    DiscoveryRunningError,
    VideoDiscoverer,
)
from tube.services.company_profiles import CompanyProfileService
from tube.services.extractions import CheckedInsight, InsightChecker, QueuedVideo, Reader, WaitingCount
from tube.services.jobs import Job, JobList, JobService, JobVideo
from tube.services.prices import PriceService, PriceToFetch
from tube.services.processing import (
    CurrentRun,
    LocalServer,
    NothingWaitingError,
    ProcessingRun,
    ProcessingService,
    ProcessingStatus,
    VideoClaimedError,
)
from tube.services.signals import CompanySignal, SignalService
from tube.services.videos import (
    CompanyList,
    TranscriptMissingError,
    VideoInsight,
    VideoNotFoundError,
    VideoService,
    VideoTranscript,
)


class FakeVideoService:
    def __init__(
        self,
        video_insights: list[VideoInsight],
        raises: Exception | None = None,
        company_profile: CompanyProfileRecord | None = None,
    ) -> None:
        self.video_insights = video_insights
        self.raises = raises
        self.company_profile = company_profile
        self.claimed: dict[str, str] = {}
        self.duration_ms: int | None = None
        self.job_id: str | None = None

    async def list_claimed(self) -> dict[str, str]:
        return self.claimed

    async def claim(
        self, job_id: str, fingerprint: str, waiting_scope: WaitingScope, video_id: str | None
    ) -> VideoTranscript | None:
        self.claims = (job_id, fingerprint, waiting_scope, video_id)
        if video_id == "gone":
            return None
        return VideoTranscript(
            id=video_id or "v1", title="t", creator_name="c", published_on=date(2026, 12, 1), transcript="text"
        )

    async def list_recent(self, limit: int, creator_id: str | None = None) -> list[VideoInsight]:
        return [video for video in self.video_insights if creator_id is None or video.creator_id == creator_id][:limit]

    async def list_companies(
        self, period: Period = Period.ALL, company_order: CompanyOrder = CompanyOrder.VIDEOS, find: str = ""
    ) -> CompanyList:
        self.period, self.company_order, self.find = period, company_order, find
        company_record = CompanyRecord(
            key="SNT.WA",
            name="Synektik <b>",
            ticker="SYN",
            summary="Bought more <i>.",
            videos=2,
            creators=1,
            last_mentioned_at=datetime(2026, 11, 28, tzinfo=UTC),
            stances={Stance.BULLISH: StanceCount(videos=2, creators=1)},
            opinions=[
                OpinionRecord(
                    stance=Stance.BULLISH,
                    conviction=Conviction.STRONG,
                    holding_period=HoldingPeriod.LONG,
                    paid_by_company=Answer.NO,
                    risks=[],
                    video_id="video1",
                    video_title="Why I buy <b>",
                    creator_name="Creator",
                    published_at=datetime(2026, 11, 28, tzinfo=UTC),
                    timestamp_s=125,
                )
            ],
            profile=self.company_profile,
        )
        unconfirmed = [
            UnconfirmedCompany(
                key="synectik", name="Synectik <i>", ticker="SYN", videos=2, status=None, checked_at=None
            ),
            UnconfirmedCompany(
                key="orlen",
                name="Orlen",
                ticker=None,
                videos=1,
                status=ProfileStatus.NOT_FOUND,
                checked_at=datetime(2026, 12, 14, tzinfo=UTC),
            ),
        ]
        return CompanyList(companies=[company_record], unconfirmed=unconfirmed)

    async def list_waiting(self, fingerprint: str, waiting_scope: WaitingScope) -> list[VideoTranscript]:
        self.waiting_scope = waiting_scope
        return [
            VideoTranscript(
                id="video1", title="Title", creator_name="Creator", published_on=date(2026, 11, 28), transcript="Text"
            )
        ]

    async def count_waiting(self) -> WaitingCount:
        return WaitingCount(new=3, on_hold=20)

    async def get_transcript(self, video_id: str) -> VideoTranscript:
        if self.raises:
            raise self.raises
        return (await self.list_waiting("", WaitingScope.ALL))[0]

    async def save_extraction(
        self,
        video_id: str,
        reader: Reader,
        model_returned: str,
        insight_draft: InsightDraft,
        duration_ms: int | None = None,
        job_id: str | None = None,
    ) -> CheckedInsight:
        if self.raises:
            raise self.raises
        self.duration_ms = duration_ms
        self.job_id = job_id
        return InsightChecker().check(insight_draft, [])

    async def save_failure(self, video_id: str, reader: Reader, error: str, job_id: str | None = None) -> None:
        if self.raises:
            raise self.raises
        self.job_id = job_id

    async def find_listing(self, symbol: str) -> CompanyProfileRecord | None:
        return _synektik_listing() if symbol == "SNT.WA" else None

    async def list_mentions(self, symbol: str) -> list[MentionRecord]:
        return [
            MentionRecord(
                video_id=video.id,
                video_title=video.title,
                creator_name=video.creator_name,
                published_at=video.published_at,
                company=company,
                listing=video.listings.get(company.key),
            )
            for video in self.video_insights
            if video.extraction and video.extraction.insight
            for company in video.extraction.insight.companies
            # as the repository: by a spelling's key, or by the listing that confirmed it
            if symbol == getattr(video.listings.get(company.key), "symbol", None)
        ]


class FakeProcessingService:
    def __init__(
        self,
        is_up: bool = True,
        raises: Exception | None = None,
        current_runs: list[CurrentRun] | None = None,
        is_idle: bool = False,
    ) -> None:
        self.is_up = is_up
        self.is_idle = is_idle
        self.raises = raises
        self.current_runs = current_runs or []
        self.started: list[tuple[int | None, WaitingScope]] = []
        self.started_videos: list[str] = []

    async def start(self, limit: int | None, waiting_scope: WaitingScope = WaitingScope.ALL) -> ProcessingRun:
        if self.raises:
            raise self.raises
        self.started.append((limit, waiting_scope))
        return ProcessingRun(job_id="job1", limit=limit or 23, model="qwen/qwen3.8-27b")

    async def start_video(self, video_id: str) -> ProcessingRun:
        if self.raises:
            raise self.raises
        self.started_videos.append(video_id)
        return ProcessingRun(job_id="job1", limit=1, model="qwen/qwen3.8-27b")

    async def get_status(self) -> ProcessingStatus:
        loaded = [ServerModel(id="qwen/qwen3.8-27b", is_loaded=True, context_length=32768)]
        return ProcessingStatus(
            waiting=WaitingCount(new=3, on_hold=20),
            outdated=0 if self.is_idle else 4,
            current_runs=self.current_runs,
            queue=[]
            if self.is_idle
            else [
                QueuedVideo(
                    id="new1",
                    title="Fresh <b>",
                    creator_id="UC1",
                    creator_name="Creator",
                    published_at=datetime(2026, 12, 15, tzinfo=UTC),
                    is_claimed=False,
                    is_new=True,
                ),
                QueuedVideo(
                    id="old1",
                    title="Older",
                    creator_id="UC1",
                    creator_name="Creator",
                    published_at=datetime(2026, 11, 2, tzinfo=UTC),
                    is_claimed=False,
                    is_new=False,
                ),
            ],
            readers=[
                ReaderActivity(
                    provider="local",
                    model="qwen/qwen3.8-27b",
                    processed=5,
                    failed=0,
                    last_processed_at=datetime.now(UTC) - timedelta(minutes=12),
                    last_failed_at=None,
                    last_error=None,
                    readings=[
                        Reading(
                            video_id="v2",
                            title="Read in time <b>",
                            status=ExtractionStatus.DONE,
                            read_at=datetime.now(UTC) - timedelta(minutes=12),
                            duration_ms=95_000,
                            error=None,
                            read_again_at=None,
                        ),
                        Reading(
                            video_id="v1",
                            title="Read before times were kept",
                            status=ExtractionStatus.DONE,
                            read_at=datetime.now(UTC) - timedelta(hours=5),
                            duration_ms=None,
                            error=None,
                            read_again_at=None,
                        ),
                    ],
                ),
                ReaderActivity(
                    provider="openai",
                    model="gpt-x",
                    processed=0,
                    failed=2,
                    last_processed_at=datetime.now(UTC) - timedelta(days=3),
                    last_failed_at=datetime.now(UTC) - timedelta(hours=2),
                    last_error='{"name": "RuntimeError", "message": "invalid API key <b>"}',
                    readings=[
                        Reading(
                            video_id="v3",
                            title="Too long",
                            status=ExtractionStatus.FAILED,
                            read_at=datetime.now(UTC) - timedelta(hours=2),
                            duration_ms=None,
                            error='{"name": "RuntimeError", "message": "the model stopped early: max_tokens reached"}',
                            read_again_at=None,
                        ),
                        Reading(
                            video_id="v4",
                            title="Read on the second try",
                            status=ExtractionStatus.FAILED,
                            read_at=datetime.now(UTC) - timedelta(hours=3),
                            duration_ms=None,
                            error="timed out",
                            read_again_at=datetime.now(UTC) - timedelta(hours=1),
                        ),
                    ],
                ),
            ],
            local_server=LocalServer(is_up=self.is_up, loaded_models=loaded if self.is_up else []),
        )


class FakeJobService:
    async def list_jobs(self) -> JobList:
        started_at = datetime.now(UTC) - timedelta(minutes=4)
        return JobList(
            active=[
                Job(
                    name="Process",
                    job_id="01a28300-aaaa-bbbb",
                    state=JobState.RUNNING,
                    started_at=started_at,
                    duration_ms=None,
                    detail="outdated, up to 4",
                    step="3 / 3",
                    step_name="One video at a time",
                    progress="2 / 4",
                    videos=[
                        JobVideo(
                            video_id="v1",
                            title="Read <b>",
                            state=ReadingState.DONE,
                            duration_ms=62_000,
                            error_message=None,
                        ),
                        JobVideo(
                            video_id="v2",
                            title="Held",
                            state=ReadingState.WAITING,
                            duration_ms=None,
                            error_message=None,
                        ),
                    ],
                    videos_left=2,
                )
            ],
            finished=[
                Job(
                    name="Check companies",
                    job_id="01a28200-cccc",
                    state=JobState.FAILED,
                    started_at=started_at,
                    duration_ms=95_000,
                    detail="",
                    step="",
                    step_name="",
                    progress="",
                    videos=[],
                    videos_left=0,
                )
            ],
            windmill_answers=True,
        )


class FakeSignalService:
    def __init__(self, fake_video_service: "FakeVideoService") -> None:
        self.fake_video_service = fake_video_service

    async def list_company_signals(self, period: Period = Period.QUARTER) -> list[CompanySignal]:
        company_record = (await self.fake_video_service.list_companies(period)).companies[0]
        prices = [
            DailyPrice(day=date(2026, 11, 27), close=120.0, adjusted_close=120.0),
            DailyPrice(day=date(2026, 12, 15), close=100.0, adjusted_close=100.0),
        ]
        return [
            CompanySignal(
                company=company_record,
                prices=prices,
                call_prices={"video1": prices[0]},
                marks={prices[0].day: Stance.BULLISH},
                praised_price=120.0,
                newest_score=1,
                older_score=None,
                change_since_praised=-1 / 6,
                signals=[Signal.CHEAPER_THAN_PRAISED],
                horizon=HoldingPeriod.LONG,
                flags=[RiskFlag.ONE_VOICE],
            ),
            CompanySignal(
                company=company_record.model_copy(update={"key": "QUIET", "name": "Quiet Corp", "profile": None}),
                prices=prices,
                call_prices={},
                marks={},
                praised_price=None,
                newest_score=1,
                older_score=None,
                change_since_praised=None,
                signals=[],
                horizon=None,
                flags=[],
            ),
        ]


class FakePriceService:
    def __init__(self) -> None:
        self.saved: dict[str, tuple[list[DailyPrice], str]] = {}

    async def list_waiting(self) -> list[PriceToFetch]:
        return [PriceToFetch(symbol="M&M.NS", since=date(2026, 10, 26))]

    async def save(self, symbol: str, daily_prices: list[DailyPrice], source: str) -> None:
        self.saved[symbol] = (daily_prices, source)


class FakeCompanyProfileService:
    def __init__(self) -> None:
        self.saved: dict[str, CompanyProfile] = {}

    async def list_waiting(self, limit: int) -> list[CompanyToProfile]:
        return [CompanyToProfile(key="SYN", name="Synektik", ticker="SYN", summary="Bought more.", symbol="SNT.WA")][
            :limit
        ]

    async def list_confirmed(self) -> list[ConfirmedSpelling]:
        return [ConfirmedSpelling(key="cyber folks", symbol="CBF.WA")]

    async def save(self, company_key: str, company_profile: CompanyProfile) -> None:
        self.saved[company_key] = company_profile


class FakeChannelService:
    def __init__(self, raises: Exception | None = None) -> None:
        self.raises = raises
        self.followed = [CreatorRecord(id="UC1", name="Creator <b>", icon_url="https://yt3.example/icon=s88")]

    async def list_followed(self) -> list[CreatorRecord]:
        return self.followed

    async def list_summaries(self) -> list[CreatorSummary]:
        return [
            CreatorSummary(
                id=creator_record.id,
                name=creator_record.name,
                icon_url=creator_record.icon_url,
                is_followed=True,
                videos=3,
                processed=2,
                first_published_at=datetime(2026, 9, 29, tzinfo=UTC),
                last_published_at=datetime(2026, 11, 28, tzinfo=UTC),
                average_watch_score=6.5,
            )
            for creator_record in self.followed
        ] + [
            CreatorSummary(
                id="UC0",
                name="Gone",
                icon_url=None,
                is_followed=False,
                videos=1,
                processed=1,
                first_published_at=None,
                last_published_at=None,
                average_watch_score=None,
            )
        ]

    async def follow(self, channel_link: str) -> CreatorRecord:
        if self.raises:
            raise self.raises
        self.followed.append(CreatorRecord(id="UC2", name=channel_link))
        return self.followed[-1]

    async def unfollow(self, channel_id: str) -> None:
        if self.raises:
            raise self.raises
        self.followed = [creator_record for creator_record in self.followed if creator_record.id != channel_id]


@pytest.fixture
def video_insight(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord], producer: Producer
) -> VideoInsight:
    video_record = build_video_record()
    checked_insight = InsightChecker().check(insight_draft, video_record.transcript or [])
    return VideoInsight(
        id=video_record.id,
        title=video_record.title,
        creator_id=video_record.creator_id,
        creator_name=video_record.creator_name,
        published_at=video_record.published_at,
        has_transcript=True,
        listings={"synektik": _synektik_listing()},
        spellings={},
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


def build_client(
    fake_video_service: FakeVideoService,
    fake_channel_service: FakeChannelService | None = None,
    fake_company_profile_service: FakeCompanyProfileService | None = None,
    fake_price_service: FakePriceService | None = None,
    fake_processing_service: FakeProcessingService | None = None,
    fake_video_discoverer: "FakeVideoDiscoverer | None" = None,
) -> TestClient:
    video_service = cast(VideoService, fake_video_service)
    channel_service = cast(ChannelService, fake_channel_service or FakeChannelService())
    company_profile_service = cast(CompanyProfileService, fake_company_profile_service or FakeCompanyProfileService())
    app = FastAPI()
    app.include_router(videos.build_router(video_service), prefix="/api")
    app.include_router(channels.build_router(channel_service), prefix="/api")
    app.include_router(profiles.build_router(company_profile_service), prefix="/api")
    app.include_router(signals.build_router(video_service), prefix="/api")
    app.include_router(prices.build_router(cast(PriceService, fake_price_service or FakePriceService())), prefix="/api")
    signal_service = cast(SignalService, FakeSignalService(fake_video_service))
    processing_service = cast(ProcessingService, fake_processing_service or FakeProcessingService())
    app.include_router(processing.build_router(processing_service), prefix="/api")
    video_discoverer = cast(VideoDiscoverer, fake_video_discoverer or FakeVideoDiscoverer())
    app.include_router(
        pages.build_router(
            video_service,
            channel_service,
            signal_service,
            processing_service,
            video_discoverer,
            cast(JobService, FakeJobService()),
        )
    )
    return TestClient(app)


def test_page_shows_company_source_and_version(video_insight: VideoInsight) -> None:
    page = build_client(FakeVideoService([video_insight])).get("/newest").text
    assert "/signals/SNT.WA" in page
    assert "watch?v=video1&amp;t=10s" in page
    assert 'aria-label="How this was read"' in page
    assert "claude-real (claude)" in page
    assert "saved by Tube abcdef1" in page
    assert "outdated: read with an older form" in page
    assert "https://i.ytimg.com/vi/video1/mqdefault.jpg" in page
    assert '<span class="badge low">4</span>' in page
    assert 'class="peek co bullish"' in page
    assert "Title &lt;b&gt;bold&lt;/b&gt;" in page


def test_newest_shows_only_confirmed_companies_under_their_listings_name(video_insight: VideoInsight) -> None:
    page = build_client(FakeVideoService([video_insight])).get("/newest").text
    assert '<a href="/signals/SNT.WA">Synektik Spolka Akcyjna</a>' in page
    unconfirmed = video_insight.model_copy(update={"listings": {}})
    assert "Synektik" not in build_client(FakeVideoService([unconfirmed])).get("/newest").text


def test_company_page_is_headed_by_its_listing(video_insight: VideoInsight) -> None:
    page = build_client(FakeVideoService([video_insight])).get("/signals/SNT.WA").text
    assert '<h1>Synektik Spolka Akcyjna <span class="dim">SNT.WA</span></h1>' in page


def test_company_page(video_insight: VideoInsight) -> None:
    client = build_client(FakeVideoService([video_insight]))
    assert "Bought more." in client.get("/signals/SNT.WA").text
    assert client.get("/signals/NONE").status_code == 404
    # a spelling is not an address: only the listing's ticker is
    assert client.get("/signals/synektik").status_code == 404
    mention = client.get("/api/signals/SNT.WA/mentions").json()[0]
    assert (mention["company"]["name"], mention["company"]["key"]) == ("Synektik", "synektik")
    assert mention["listing"]["name"] == "Synektik Spolka Akcyjna"


reader = {"provider": "local", "model_requested": "qwen-test", "fingerprint": "agent-hash"}


def test_extraction_schema_keeps_the_field_order_and_forbids_extra_fields() -> None:
    schema = build_client(FakeVideoService([])).get("/api/videos/extraction-schema").json()
    assert list(schema["properties"]) == list(InsightDraft.model_fields)
    assert schema["additionalProperties"] is False


def test_waiting_videos_need_the_readers_version() -> None:
    client = build_client(FakeVideoService([]))
    assert client.get("/api/videos/waiting").status_code == 422
    assert client.get("/api/videos/waiting", params={"fingerprint": "agent-hash"}).json()[0]["transcript"] == "Text"


def test_waiting_videos_are_all_unless_only_new_ones_are_asked_for() -> None:
    fake_video_service = FakeVideoService([])
    client = build_client(fake_video_service)
    client.get("/api/videos/waiting", params={"fingerprint": "agent-hash"})
    assert fake_video_service.waiting_scope == WaitingScope.ALL
    client.get("/api/videos/waiting", params={"fingerprint": "agent-hash", "scope": "new"})
    assert fake_video_service.waiting_scope == WaitingScope.NEW
    assert client.get("/api/videos/waiting", params={"fingerprint": "agent-hash", "scope": "old"}).status_code == 422
    assert client.get("/api/videos/waiting/count").json() == {"new": 3, "on_hold": 20}


def test_extraction_from_a_reader_is_saved(insight_draft: InsightDraft) -> None:
    fake_video_service = FakeVideoService([])
    client = build_client(fake_video_service)
    body = {"reader": reader, "model_returned": "qwen-real", "insight_draft": insight_draft.model_dump()}
    response = client.put("/api/videos/video1/extraction", json=body | {"duration_ms": 95_000, "job_id": "run-1"})
    assert response.status_code == 200
    assert response.json()["insight"]["summary"] == "About purchases."
    assert fake_video_service.duration_ms == 95_000
    assert fake_video_service.job_id == "run-1"
    assert client.put("/api/videos/video1/extraction", json=body).status_code == 200
    assert fake_video_service.duration_ms is None
    assert client.post("/api/videos/video1/failures", json={"reader": reader, "error": "no JSON"}).status_code == 204


@pytest.mark.parametrize(
    ("error", "status"), [(None, 200), (VideoNotFoundError(), 404), (TranscriptMissingError(), 409)]
)
def test_transcript_of_one_video(error: Exception | None, status: int) -> None:
    response = build_client(FakeVideoService([], raises=error)).get("/api/videos/video1/transcript")
    assert response.status_code == status


@pytest.mark.parametrize(("error", "status"), [(VideoNotFoundError(), 404), (TranscriptMissingError(), 409)])
def test_extraction_errors(insight_draft: InsightDraft, error: Exception, status: int) -> None:
    client = build_client(FakeVideoService([], raises=error))
    body = {"reader": reader, "model_returned": "qwen-real", "insight_draft": insight_draft.model_dump()}
    assert client.put("/api/videos/video1/extraction", json=body).status_code == status


def test_failure_for_an_unknown_video() -> None:
    client = build_client(FakeVideoService([], raises=VideoNotFoundError()))
    assert client.post("/api/videos/video9/failures", json={"reader": reader, "error": "x"}).status_code == 404


def test_channels_are_added_and_removed() -> None:
    client = build_client(FakeVideoService([]))
    link = {"link": "@new"}
    assert client.post("/api/channels", json=link).status_code == 422
    assert client.post("/api/channels", json=link, headers={"X-Tube-Action": "follow"}).status_code == 201
    assert client.delete("/api/channels/UC1").status_code == 204
    assert client.get("/api/channels").json() == [{"id": "UC2", "name": "@new", "icon_url": None}]


def test_channel_name_is_escaped() -> None:
    assert "Creator &lt;b&gt;" in build_client(FakeVideoService([])).get("/channels").text


def test_channels_page_lists_the_channels_and_adds_and_removes_them() -> None:
    client = build_client(FakeVideoService([]))
    channels_page = client.get("/channels").text
    assert "<td>3</td>\n      <td>2</td>" in channels_page
    assert '<th colspan="3" class="group">Videos</th>' in channels_page
    assert channels_page.index("Discovered") < channels_page.index(">Processed<") < channels_page.index(">Waiting<")
    assert "<td>6.5</td>" in channels_page
    assert "<td>29 Sep &ndash; 28 Nov 2026</td>" in channels_page
    assert channels_page.count('class="channel-icon" src="https://yt3.example/icon=s88"') == 1
    assert "removed" in channels_page
    assert 'id="follow"' in channels_page
    # only a followed channel can be removed: UC0 is the one already removed
    assert 'data-unfollow="UC1"' in channels_page
    assert 'data-unfollow="UC0"' not in channels_page
    assert "costs money" not in channels_page


def test_each_glance_page_shows_only_its_own_tabs() -> None:
    client = build_client(FakeVideoService([]))
    for path in ["/signals", "/newest"]:
        page = client.get(path).text
        assert 'href="/newest"' in page
        assert 'href="/jobs"' not in page
    for path in ["/channels", "/channels/UC1", "/jobs"]:
        page = client.get(path).text
        assert 'href="/jobs"' in page
        assert 'href="/newest"' not in page


def test_channel_page_lists_only_its_videos_with_the_tab_marked(video_insight: VideoInsight) -> None:
    client = build_client(FakeVideoService([video_insight]))
    page = client.get("/channels/UC1").text
    assert "Newest videos of" in page
    assert "watch?v=video1" in page
    assert '<a href="/channels" aria-current="page">' in page
    assert 'href="/channels/UC1"' in client.get("/newest").text
    assert 'href="/channels/UC1"' in client.get("/channels").text
    assert client.get("/channels/UC9").status_code == 404


@pytest.mark.parametrize(("error", "status"), [(ChannelNotFoundError(), 404), (YoutubeUnavailableError(), 502)])
def test_follow_errors(error: Exception, status: int) -> None:
    client = build_client(FakeVideoService([]), FakeChannelService(raises=error))
    response = client.post("/api/channels", json={"link": "x"}, headers={"X-Tube-Action": "follow"})
    assert response.status_code == status


def test_unfollow_unknown_channel() -> None:
    client = build_client(FakeVideoService([]), FakeChannelService(raises=ChannelNotFollowedError()))
    assert client.delete("/api/channels/UC9").status_code == 404


class FakeVideoDiscoverer:
    def __init__(self, raises: Exception | None = None, progress: DiscoveryProgress | None = None) -> None:
        self.raises = raises
        self.progress = progress
        self.spans: list[tuple[str | None, date, date]] = []

    async def preview_span(self, channel_id: str | None, published_from: date, published_to: date) -> DiscoveryPreview:
        if self.raises:
            raise self.raises
        return DiscoveryPreview(channels=1, listed=12, stored=3)

    async def discover_span(self, channel_id: str | None, published_from: date, published_to: date) -> DiscoveryReport:
        if self.raises:
            raise self.raises
        self.spans.append((channel_id, published_from, published_to))
        return DiscoveryReport(channels=1, new_videos=9, transcripts=9, icons=0)

    async def discover_once(self) -> DiscoveryReport:
        if self.raises:
            raise self.raises
        return DiscoveryReport(channels=2, new_videos=1, transcripts=1, icons=0)


def build_discoveries_client(fake_video_discoverer: FakeVideoDiscoverer) -> TestClient:
    app = FastAPI()
    app.include_router(discoveries.build_router(cast(VideoDiscoverer, fake_video_discoverer)), prefix="/api")
    return TestClient(app)


def test_discovery_needs_the_header_and_reports() -> None:
    client = build_discoveries_client(FakeVideoDiscoverer())
    assert client.post("/api/discoveries").status_code == 422
    response = client.post("/api/discoveries", headers={"X-Tube-Action": "discover"})
    assert response.json() == {"channels": 2, "new_videos": 1, "transcripts": 1, "icons": 0}


def test_second_discovery_is_refused() -> None:
    client = build_discoveries_client(FakeVideoDiscoverer(raises=DiscoveryRunningError()))
    assert client.post("/api/discoveries", headers={"X-Tube-Action": "discover"}).status_code == 409


def test_signals_lists_every_company_findable_with_what_it_is() -> None:
    page = build_client(FakeVideoService([])).get("/signals").text
    assert '<a href="/signals/SNT.WA">Synektik &lt;b&gt;</a>' in page
    assert '2 bullish <span class="dim">&middot; 1 channel</span>' in page
    assert '<a href="/signals" aria-current="page">Signals</a>' in page
    assert ">Companies</a>" not in page
    assert 'href="/docs" target="_blank"' in page
    assert 'data-find="synektik &lt;b&gt; syn synektik &lt;b&gt; syn"' in page
    assert 'id="find" type="search"' in page
    assert 'aria-label="About Opinions"' in page
    assert '<span class="tag none">0 bearish</span>' in page
    assert "Bought more &lt;i&gt;." in page
    assert "Last mentioned " in page


def test_an_opinion_chip_opens_its_videos_at_the_moment_said() -> None:
    page = build_client(FakeVideoService([])).get("/signals").text
    assert 'href="https://www.youtube.com/watch?v=video1&amp;t=125s"' in page
    assert '<span class="strength strong">strong</span> Why I buy &lt;b&gt;' in page
    assert "Creator &middot; 28 Nov 2026 &middot; at 2:05" in page


def test_signals_marks_its_period() -> None:
    fake_video_service = FakeVideoService([])
    client = build_client(fake_video_service)
    page = client.get("/signals").text
    assert fake_video_service.period == Period.QUARTER
    assert 'aria-current="true">3 months</a>' in page
    assert client.get("/signals", params={"period": "decade"}).status_code == 422


synektik_profile = {
    "status": "found",
    "symbol": "SNT.WA",
    "name": "Synektik Spolka Akcyjna",
    "exchange": "WSE",
    "sector": "Healthcare",
    "industry": "Medical Devices",
    "description": "Sells <b>imaging</b> equipment.",
    "currency": "PLN",
    "market_cap": 1_500_000_000,
    "beta": 0.43,
    "trailing_pe": 16.1,
    "source": "yahoo_finance",
}


def test_profiles_are_listed_for_a_fetcher_and_saved() -> None:
    fake_company_profile_service = FakeCompanyProfileService()
    client = build_client(FakeVideoService([]), fake_company_profile_service=fake_company_profile_service)
    assert client.get("/api/profiles/waiting").json() == [
        {"key": "SYN", "name": "Synektik", "ticker": "SYN", "summary": "Bought more.", "symbol": "SNT.WA"}
    ]
    assert client.put("/api/profiles/SYN", json=synektik_profile).status_code == 204
    assert fake_company_profile_service.saved["SYN"].symbol == "SNT.WA"
    assert client.put("/api/profiles/SYN", json={**synektik_profile, "status": "maybe"}).status_code == 422
    # a key is a name, and a name may hold a slash
    assert client.put("/api/profiles/lifestrategy%2060%2F40", json=synektik_profile).status_code == 204
    assert fake_company_profile_service.saved["lifestrategy 60/40"].symbol == "SNT.WA"
    assert client.get("/api/profiles/confirmed").json() == [{"key": "cyber folks", "symbol": "CBF.WA"}]


def test_a_confirmed_company_shows_the_listing_and_its_source() -> None:
    company_profile = CompanyProfileRecord.model_validate(
        {**synektik_profile, "company_key": "SNT.WA", "fetched_at": datetime(2026, 12, 15, tzinfo=UTC)}
    )
    page = build_client(FakeVideoService([], company_profile=company_profile)).get("/signals").text
    assert ">Synektik Spolka Akcyjna</a>" in page
    assert "Healthcare / Medical Devices" in page
    assert "Sells &lt;b&gt;imaging&lt;/b&gt; equipment." in page
    assert "1.5 bn PLN" in page
    assert "Yahoo Finance</a>, fetched 15 Dec 2026" in page


def test_the_page_lists_the_unconfirmed_companies_it_left_out() -> None:
    page = build_client(FakeVideoService([])).get("/signals").text
    assert '<details class="left-out">' in page
    assert "2 companies left out: not confirmed by stock market data" in page
    assert "Synectik &lt;i&gt;" in page
    assert "not checked yet" in page
    assert "no listing found, 14 Dec" in page


def test_prices_are_listed_for_a_fetcher_and_saved_under_any_symbol() -> None:
    fake_price_service = FakePriceService()
    client = build_client(FakeVideoService([]), fake_price_service=fake_price_service)
    assert client.get("/api/prices/waiting").json() == [{"symbol": "M&M.NS", "since": "2026-10-26"}]
    price_series = {"source": "yahoo_finance", "prices": [{"day": "2026-10-27", "close": 21.5, "adjusted_close": 21.0}]}
    assert client.put("/api/prices/M%26M.NS", json=price_series).status_code == 204
    daily_prices, source = fake_price_service.saved["M&M.NS"]
    assert (daily_prices[0].day, daily_prices[0].close, source) == (date(2026, 10, 27), 21.5, "yahoo_finance")
    no_price = {"source": "yahoo_finance", "prices": [{"day": "2026-10-27", "close": 0, "adjusted_close": 0}]}
    assert client.put("/api/prices/M%26M.NS", json=no_price).status_code == 422


def _synektik_listing() -> CompanyProfileRecord:
    return CompanyProfileRecord.model_validate(
        {**synektik_profile, "company_key": "SNT.WA", "fetched_at": datetime(2026, 12, 15, tzinfo=UTC)}
    )


def test_signals_is_the_first_tab_and_the_root_opens_it() -> None:
    client = build_client(FakeVideoService([]))
    response = client.get("/", follow_redirects=False)
    assert response.headers["location"] == "/signals"
    page = client.get("/newest").text
    assert page.index('href="/signals"') < page.index('href="/newest"')


def test_signals_page_shows_the_change_since_praised_its_signal_and_its_risks() -> None:
    page = build_client(FakeVideoService([])).get("/signals").text
    assert '<a href="/signals" aria-current="page">Signals</a>' in page
    assert "-16.7%" in page
    assert "cheaper than when praised" in page
    assert "one voice" in page
    assert "years" in page
    assert '<circle class="bullish"' in page
    assert "Why I buy &lt;b&gt;" in page
    assert 'aria-label="Bullish videos about' in page
    assert "100.00 ÷ 120.00 \u2212 1 = -16.7%" in page


def test_signals_lists_companies_with_a_signal_first_and_the_rest_below() -> None:
    page = build_client(FakeVideoService([])).get("/signals?period=year").text
    others = page.index('<h2 class="others">1 other company, no signal')
    assert page.index("cheaper than when praised") < others < page.index("Quiet Corp")
    assert '<span class="tag none">0 bearish</span>' in page


def test_channels_page_shows_processing_the_queue_the_loaded_model_and_a_failing_reader() -> None:
    page = build_client(FakeVideoService([])).get("/channels").text
    assert '<td><span class="bullish">1 new</span> &middot; 1 on hold</td>' in page
    assert '<span class="count live">3</span> new' in page
    assert '<span class="count">20</span> on hold' in page
    assert 'qwen/qwen3.8-27b</span> <span class="dim">loaded &middot; context 32,768' in page
    assert "12 min ago" in page
    assert 'class="dot down"></span>gpt-x' in page
    assert "invalid API key &lt;b&gt;" in page
    assert page.index("Fresh &lt;b&gt;") < page.index(">Older</a>")
    assert '<td class="when">02 Nov 2026</td>' in page
    assert '<span class="tag">on hold</span>' in page


def test_channels_page_lists_on_hover_what_each_reader_read_and_failed_lately() -> None:
    page = build_client(FakeVideoService([])).get("/channels").text
    assert '<span class="peek good" tabindex="0">5 processed<span class="pop">' in page
    assert 'Read in time &lt;b&gt; <span class="dim">&middot; 1 min 35 s &middot; 12 min ago</span>' in page
    assert 'Read before times were kept <span class="dim">&middot; time not recorded &middot; 5 h ago</span>' in page
    assert '<span class="peek bearish" tabindex="0">2 failed<span class="pop">' in page
    assert '<span class="bearish">the model stopped early: max_tokens reached</span>' in page
    assert 'Too long <span class="dim">&middot; 2 h ago</span> <span class="dim">&middot; not read again</span>' in page
    assert (
        'Read on the second try <span class="dim">&middot; 3 h ago</span> <span class="good">&middot; read again 1 h ago</span>'
        in page
    )


def test_channels_page_offers_only_followed_channels_to_discover_and_a_waiting_queue_to_process() -> None:
    page = build_client(FakeVideoService([])).get("/channels").text
    assert '<form id="discover">' in page
    assert '<option value="">All followed channels (1)</option>' in page
    assert '<option value="UC1" data-first="2026-09-29">' in page
    assert '<option value="UC0"' not in page
    assert 'max="2" value="2"' in page
    assert "Process all (2)" in page
    assert 'Process (<span id="process-count">2</span> of 2)' in page
    assert "watch score, not YouTube" in page


def test_processing_starts_only_with_the_header() -> None:
    client = build_client(FakeVideoService([]))
    assert client.post("/api/processing", json={"limit": 5}).status_code == 422
    response = client.post("/api/processing", json={"limit": 5}, headers={"X-Tube-Action": "process"})
    assert response.status_code == 202
    assert response.json() == {"job_id": "job1", "limit": 5, "model": "qwen/qwen3.8-27b"}
    assert client.post("/api/processing", json={"limit": 0}, headers={"X-Tube-Action": "process"}).status_code == 422


@pytest.mark.parametrize(
    ("error", "status"),
    [(NothingWaitingError(), 409), (WindmillUnavailableError(), 502)],
)
def test_processing_errors(error: Exception, status: int) -> None:
    client = build_client(FakeVideoService([]), fake_processing_service=FakeProcessingService(raises=error))
    response = client.post("/api/processing", json={}, headers={"X-Tube-Action": "process"})
    assert response.status_code == status


def test_channels_page_says_how_to_start_a_server_that_does_not_answer() -> None:
    client = build_client(FakeVideoService([]), fake_processing_service=FakeProcessingService(is_up=False))
    page = client.get("/channels").text
    assert "LM Studio does not answer." in page
    assert "lms server start --bind 172.17.0.1 --port 1234" in page


def test_processing_status_as_json() -> None:
    status = build_client(FakeVideoService([])).get("/api/processing").json()
    assert status["waiting"] == {"new": 3, "on_hold": 20}
    assert status["local_server"]["is_up"] is True
    assert [reader["provider"] for reader in status["readers"]] == ["local", "openai"]


span = {"channel_id": "UC1", "published_from": "2026-11-01", "published_to": "2026-11-30"}


def test_a_span_is_previewed_then_discovered_with_the_header() -> None:
    fake_video_discoverer = FakeVideoDiscoverer()
    client = build_discoveries_client(fake_video_discoverer)
    assert client.get("/api/discoveries/preview", params=span).json() == {"channels": 1, "listed": 12, "stored": 3}
    assert client.post("/api/discoveries/span", json=span).status_code == 422
    response = client.post("/api/discoveries/span", json=span, headers={"X-Tube-Action": "discover"})
    assert response.json()["new_videos"] == 9
    assert fake_video_discoverer.spans == [("UC1", date(2026, 11, 1), date(2026, 11, 30))]


def test_a_span_without_a_channel_is_for_every_followed_channel() -> None:
    fake_video_discoverer = FakeVideoDiscoverer()
    client = build_discoveries_client(fake_video_discoverer)
    every_channel = {"published_from": "2026-11-01", "published_to": "2026-11-30"}
    assert client.get("/api/discoveries/preview", params=every_channel).status_code == 200
    client.post("/api/discoveries/span", json=every_channel, headers={"X-Tube-Action": "discover"})
    assert fake_video_discoverer.spans == [(None, date(2026, 11, 1), date(2026, 11, 30))]


def test_a_span_ending_before_it_starts_is_refused() -> None:
    client = build_discoveries_client(FakeVideoDiscoverer())
    backwards = {**span, "published_from": "2026-12-01"}
    assert client.get("/api/discoveries/preview", params=backwards).status_code == 422


@pytest.mark.parametrize(
    ("raises", "status_code"),
    [(ChannelNotFollowedError(), 404), (DiscoveryRunningError(), 409), (YoutubeUnavailableError("x"), 502)],
)
def test_span_discovery_errors(raises: Exception, status_code: int) -> None:
    client = build_discoveries_client(FakeVideoDiscoverer(raises=raises))
    assert (
        client.post("/api/discoveries/span", json=span, headers={"X-Tube-Action": "discover"}).status_code
        == status_code
    )


def test_outdated_videos_are_counted_and_processed_again_by_scope() -> None:
    fake_processing_service = FakeProcessingService()
    client = build_client(FakeVideoService([]), fake_processing_service=fake_processing_service)
    page = client.get("/channels").text
    assert '<span class="count">4</span> outdated' in page
    assert "Reprocess outdated (4)" in page
    body = {"limit": None, "scope": "outdated"}
    assert client.post("/api/processing", json=body, headers={"X-Tube-Action": "process"}).status_code == 202
    assert fake_processing_service.started == [(None, WaitingScope.OUTDATED)]


def test_runs_going_show_how_far_each_got_and_leave_the_buttons_on(video_insight: VideoInsight) -> None:
    current_runs = [
        CurrentRun(job_id="job2", started_at=None, video_id="video9", scope=None, done=0, total=None),
        CurrentRun(job_id="job1", started_at=None, video_id=None, scope=WaitingScope.OUTDATED, done=1, total=4),
    ]
    client = build_client(
        FakeVideoService([video_insight]), fake_processing_service=FakeProcessingService(current_runs=current_runs)
    )
    page = client.get("/channels").text
    assert "Reprocessing now: one video" in page
    assert "video 2 of 4 (outdated)" in page
    assert "waiting for a worker" in page
    # a second run takes only videos the first does not hold
    assert '<button type="button" id="process-all">Process all (2)</button>' in page


def test_a_video_a_job_holds_says_so_in_place_of_its_button(video_insight: VideoInsight) -> None:
    fake_video_service = FakeVideoService([video_insight])
    fake_video_service.claimed = {"video1": "job1"}
    page = build_client(fake_video_service).get("/newest").text
    assert "processing now" in page
    assert 'data-video="video1"' not in page


def test_a_job_claims_the_next_video_or_the_one_it_names() -> None:
    fake_video_service = FakeVideoService([])
    client = build_client(fake_video_service)
    body = {"job_id": "job1", "fingerprint": "reader@1 qwen", "scope": "outdated"}
    assert client.post("/api/videos/claims", json=body).json()["id"] == "v1"
    assert fake_video_service.claims == ("job1", "reader@1 qwen", WaitingScope.OUTDATED, None)
    assert client.post("/api/videos/claims", json={**body, "video_id": "gone"}).json() is None


def test_one_video_is_processed_again_only_with_the_header(video_insight: VideoInsight) -> None:
    fake_processing_service = FakeProcessingService()
    client = build_client(FakeVideoService([video_insight]), fake_processing_service=fake_processing_service)
    assert (
        '<button type="button" class="process-again" data-video="video1">Reprocess</button>'
        in client.get("/newest").text
    )
    assert client.post("/api/processing/videos/video1").status_code == 422
    response = client.post("/api/processing/videos/video1", headers={"X-Tube-Action": "process"})
    assert response.status_code == 202
    assert fake_processing_service.started_videos == ["video1"]


@pytest.mark.parametrize(
    ("error", "status"),
    [(VideoNotFoundError(), 404), (TranscriptMissingError(), 409), (VideoClaimedError(), 409)],
)
def test_processing_one_video_errors(error: Exception, status: int) -> None:
    client = build_client(FakeVideoService([]), fake_processing_service=FakeProcessingService(raises=error))
    response = client.post("/api/processing/videos/v1", headers={"X-Tube-Action": "process"})
    assert response.status_code == status


def test_the_process_buttons_stay_in_place_but_off_when_there_is_nothing_to_take() -> None:
    client = build_client(FakeVideoService([]), fake_processing_service=FakeProcessingService(is_idle=True))
    page = client.get("/channels").text
    assert '<button type="button" id="process-all" disabled>Process all (0)</button>' in page
    assert '<button type="button" id="process-outdated" disabled>Reprocess outdated (0)</button>' in page
    assert "Nothing waits that a run does not hold already, and nothing is outdated" in page


def test_a_running_discovery_shows_how_far_it_got() -> None:
    progress = DiscoveryProgress(
        started_at=datetime.now(UTC) - timedelta(minutes=3),
        published_from=date(2026, 11, 25),
        published_to=date(2026, 11, 30),
        step=DiscoveryStep.PAGES,
        channel_name="Zawód Inwestor",
        channel_number=2,
        channels=2,
        done=4,
        total=9,
    )
    fake_video_discoverer = FakeVideoDiscoverer(progress=progress)
    client = build_client(FakeVideoService([]), fake_video_discoverer=fake_video_discoverer)
    page = client.get("/channels").text
    assert "Zawód Inwestor (channel 2 of 2), reading video pages, 5 of 9" in page
    assert "25 Nov &ndash; 30 Nov 2026 &middot; started 3 min ago" in page
    assert build_discoveries_client(fake_video_discoverer).get("/api/discoveries/current").json()["done"] == 4
    assert "Discovering now" not in build_client(FakeVideoService([])).get("/channels").text
    assert build_discoveries_client(FakeVideoDiscoverer()).get("/api/discoveries/current").json() is None


def test_the_jobs_tab_lists_jobs_going_and_finished() -> None:
    page = build_client(FakeVideoService([])).get("/jobs").text
    assert '<a href="/jobs" aria-current="page">Jobs</a>' in page
    assert '<td>3 / 3 <span class="dim">One video at a time</span></td>' in page
    assert "<th>Step</th><th>Progress</th>" in page
    assert "outdated, up to 4" in page
    assert "1 min 35 s" in page
    assert '<td class="bearish">failed</td>' in page


def test_the_jobs_tab_lists_on_hover_a_runs_videos_and_where_each_stands() -> None:
    page = build_client(FakeVideoService([])).get("/jobs").text
    assert '<span class="peek good" tabindex="0">2 / 4<span class="pop">' in page
    assert 'Read &lt;b&gt; <span class="good">&middot; read in 1 min 2 s</span>' in page
    assert 'Held <span class="dim">&middot; waiting for the graphics card' in page
    assert '<span class="dim">2 more to claim</span>' in page
    # a finished job with no videos opens nothing
    assert "<td>1 min 35 s</td>" in page
