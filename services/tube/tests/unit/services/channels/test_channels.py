import asyncio
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from tube.clients.youtube import ChannelFeed, FeedVideo, ListedVideo, YoutubeClient, YoutubeUnavailableError
from tube.repositories.creators import CreatorRecord, CreatorRepository
from tube.repositories.videos import NewVideo, VideoRecord, VideoRepository
from tube.schemas import TranscriptLine
from tube.services.channels import (
    ChannelNotFollowedError,
    ChannelService,
    DiscoveryPreview,
    DiscoveryReport,
    DiscoveryRunningError,
    VideoDiscoverer,
)

now = datetime.now(UTC)
# id: (YouTube's approximate date, the exact one on the video's page), as days before now
channel_videos = {"a": (10, 10), "b": (25, 25), "stored": (30, 30), "e": (41, 42), "c": (45, 38)}


class FakeYoutubeClient:
    def __init__(self) -> None:
        self.pages_read: list[str] = []

    async def list_videos(self, channel_id: str, back_to: datetime) -> list[ListedVideo]:
        listed_videos = [
            ListedVideo(id=video_id, approximate_published_at=now - timedelta(days=approximate))
            for video_id, (approximate, _) in channel_videos.items()
        ]
        return [listed_video for listed_video in listed_videos if listed_video.approximate_published_at >= back_to]

    async def fetch_video(self, video_id: str) -> FeedVideo:
        self.pages_read.append(video_id)
        return FeedVideo(
            id=video_id, title=f"Title {video_id}", published_at=now - timedelta(days=channel_videos[video_id][1])
        )

    async def find_channel_id(self, channel_link: str) -> str:
        return f"id of {channel_link}"

    async def fetch_feed(self, channel_id: str) -> ChannelFeed:
        video = FeedVideo(id=f"video of {channel_id}", title="Title", published_at=datetime(2026, 12, 1, tzinfo=UTC))
        return ChannelFeed(channel_id=channel_id, name=f"name of {channel_id}", videos=[video])

    async def fetch_transcript(self, video_id: str) -> list[TranscriptLine]:
        return [TranscriptLine(start_s=0, text="text")]

    async def fetch_icon_url(self, channel_id: str) -> str:
        if channel_id == "UC2":
            raise YoutubeUnavailableError("no picture")
        return f"icon of {channel_id}"


class FakeCreatorRepository:
    def __init__(self, followed: list[CreatorRecord]) -> None:
        self.followed = followed
        self.started = asyncio.Event()
        self.may_finish = asyncio.Event()
        self.may_finish.set()
        self.icons: dict[str, str] = {}

    async def list_followed(self) -> list[CreatorRecord]:
        self.started.set()
        await self.may_finish.wait()
        return self.followed

    async def follow(self, creator_record: CreatorRecord) -> None:
        self.followed.append(creator_record)

    async def list_icons_due(self, checked_before: datetime) -> list[str]:
        self.icons_checked_before = checked_before
        return [creator_record.id for creator_record in self.followed]

    async def save_icon(self, creator_id: str, icon_url: str) -> None:
        self.icons[creator_id] = icon_url


class FakeVideoRepository:
    def __init__(self) -> None:
        self.without_transcript: list[VideoRecord] = []
        self.transcripts: dict[str, list[TranscriptLine]] = {}

    async def list_stored_ids(self, video_ids: list[str]) -> set[str]:
        return {"stored"} & set(video_ids)

    async def add_new(self, creator_id: str, creator_name: str, new_videos: list[NewVideo]) -> int:
        self.without_transcript += [
            VideoRecord(
                id=new_video.id,
                title=new_video.title,
                creator_id=creator_id,
                creator_name=creator_name,
                published_at=new_video.published_at,
                transcript=None,
            )
            for new_video in new_videos
        ]
        return len(new_videos)

    async def list_without_transcript(self, found_within: timedelta) -> list[VideoRecord]:
        return self.without_transcript

    async def save_transcript(self, video_id: str, transcript: list[TranscriptLine]) -> None:
        self.transcripts[video_id] = transcript


def _build_video_discoverer(
    fake_creator_repository: FakeCreatorRepository,
    fake_youtube_client: FakeYoutubeClient | None = None,
) -> tuple[VideoDiscoverer, FakeVideoRepository]:
    fake_video_repository = FakeVideoRepository()
    video_discoverer = VideoDiscoverer(
        cast(YoutubeClient, fake_youtube_client or FakeYoutubeClient()),
        cast(CreatorRepository, fake_creator_repository),
        cast(VideoRepository, fake_video_repository),
        caption_pause=timedelta(0),
    )
    return video_discoverer, fake_video_repository


def test_discovery_reports_what_it_did_and_a_failed_picture_waits_for_the_next() -> None:
    fake_creator_repository = FakeCreatorRepository(
        [CreatorRecord(id="UC1", name="One"), CreatorRecord(id="UC2", name="Two")]
    )
    video_discoverer, fake_video_repository = _build_video_discoverer(fake_creator_repository)

    discovery_report = asyncio.run(video_discoverer.discover_once())

    assert discovery_report == DiscoveryReport(channels=2, new_videos=2, transcripts=2, icons=1)
    assert set(fake_video_repository.transcripts) == {"video of UC1", "video of UC2"}
    assert fake_creator_repository.icons == {"UC1": "icon of UC1"}
    assert datetime.now(UTC) - fake_creator_repository.icons_checked_before > timedelta(hours=23)


def test_second_discovery_is_refused_while_one_runs() -> None:
    async def run() -> None:
        fake_creator_repository = FakeCreatorRepository([])
        fake_creator_repository.may_finish.clear()
        video_discoverer, _ = _build_video_discoverer(fake_creator_repository)
        first = asyncio.create_task(video_discoverer.discover_once())
        async with asyncio.timeout(5):
            await fake_creator_repository.started.wait()
            with pytest.raises(DiscoveryRunningError):
                await video_discoverer.discover_once()
            fake_creator_repository.may_finish.set()
            await first
        # free again once the first is done
        await video_discoverer.discover_once()

    asyncio.run(run())


def test_follow_saves_the_channel_without_discovering_its_videos() -> None:
    fake_creator_repository = FakeCreatorRepository([])
    channel_service = ChannelService(
        cast(YoutubeClient, FakeYoutubeClient()), cast(CreatorRepository, fake_creator_repository)
    )

    creator_record = asyncio.run(channel_service.follow("@new"))

    assert creator_record == CreatorRecord(id="id of @new", name="name of id of @new")
    assert fake_creator_repository.followed == [creator_record]


span = ((now - timedelta(days=40)).date(), (now - timedelta(days=20)).date())


def test_preview_counts_by_youtubes_approximate_dates_and_says_how_many_are_stored() -> None:
    video_discoverer, _ = _build_video_discoverer(FakeCreatorRepository([CreatorRecord(id="UC1", name="One")]))
    assert asyncio.run(video_discoverer.preview_span("UC1", *span)) == DiscoveryPreview(channels=1, listed=2, stored=1)


def test_a_span_is_discovered_by_exact_dates_reading_only_pages_of_videos_not_stored() -> None:
    fake_youtube_client = FakeYoutubeClient()
    video_discoverer, fake_video_repository = _build_video_discoverer(
        FakeCreatorRepository([CreatorRecord(id="UC1", name="One")]), fake_youtube_client
    )

    discovery_report = asyncio.run(video_discoverer.discover_span("UC1", *span))

    # "c" seemed too old and "e" seemed in: their pages decide
    assert sorted(fake_youtube_client.pages_read) == ["a", "b", "c", "e"]
    assert [video_record.id for video_record in fake_video_repository.without_transcript] == ["b", "c"]
    assert set(fake_video_repository.transcripts) == {"b", "c"}
    assert discovery_report == DiscoveryReport(channels=1, new_videos=2, transcripts=2, icons=0)


def test_videos_of_a_channel_not_followed_are_not_discovered() -> None:
    video_discoverer, _ = _build_video_discoverer(FakeCreatorRepository([]))
    with pytest.raises(ChannelNotFollowedError):
        asyncio.run(video_discoverer.discover_span("UC9", *span))


def test_a_span_without_a_channel_covers_every_followed_channel() -> None:
    fake_youtube_client = FakeYoutubeClient()
    video_discoverer, fake_video_repository = _build_video_discoverer(
        FakeCreatorRepository([CreatorRecord(id="UC1", name="One"), CreatorRecord(id="UC2", name="Two")]),
        fake_youtube_client,
    )

    discovery_preview = asyncio.run(video_discoverer.preview_span(None, *span))
    discovery_report = asyncio.run(video_discoverer.discover_span(None, *span))

    # the fake gives both channels the same videos, so "stored" counts once
    assert discovery_preview == DiscoveryPreview(channels=2, listed=4, stored=1)
    assert {video_record.creator_id for video_record in fake_video_repository.without_transcript} == {"UC1", "UC2"}
    assert discovery_report.channels == 2
    assert discovery_report.new_videos == 4


def test_a_discovery_says_how_far_it_got_while_it_runs_and_nothing_after() -> None:
    seen: list[tuple[str, str | None, int, int | None]] = []

    class WatchedYoutubeClient(FakeYoutubeClient):
        async def fetch_video(self, video_id: str) -> FeedVideo:
            progress = video_discoverer.progress
            assert progress is not None
            seen.append((progress.step, progress.channel_name, progress.done, progress.total))
            return await super().fetch_video(video_id)

    video_discoverer, _ = _build_video_discoverer(
        FakeCreatorRepository([CreatorRecord(id="UC1", name="One")]), WatchedYoutubeClient()
    )
    asyncio.run(video_discoverer.discover_span("UC1", *span))

    # four pages to read, the stored video left out
    assert seen == [("pages", "One", done, 4) for done in range(4)]
    assert video_discoverer.progress is None
