import asyncio
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from tube.clients.youtube import ChannelFeed, FeedVideo, YoutubeClient
from tube.repositories.creators import CreatorRecord, CreatorRepository
from tube.repositories.videos import NewVideo, VideoRecord, VideoRepository
from tube.schemas import TranscriptLine
from tube.services.channels import ChannelService, ChannelWatcher, CheckReport, CheckRunningError
from tube.services.extractions import ExtractionService, ReadCount


class FakeYoutubeClient:
    async def find_channel_id(self, channel_link: str) -> str:
        return f"id of {channel_link}"

    async def fetch_feed(self, channel_id: str) -> ChannelFeed:
        video = FeedVideo(id=f"video of {channel_id}", title="Title", published_at=datetime(2026, 12, 1, tzinfo=UTC))
        return ChannelFeed(channel_id=channel_id, name=f"name of {channel_id}", videos=[video])

    async def fetch_transcript(self, video_id: str) -> list[TranscriptLine]:
        return [TranscriptLine(start_s=0, text="text")]


class FakeCreatorRepository:
    def __init__(self, followed: list[CreatorRecord]) -> None:
        self.followed = followed

    async def list_followed(self) -> list[CreatorRecord]:
        return self.followed

    async def follow(self, creator_record: CreatorRecord) -> None:
        self.followed.append(creator_record)


class FakeVideoRepository:
    def __init__(self) -> None:
        self.without_transcript: list[VideoRecord] = []
        self.transcripts: dict[str, list[TranscriptLine]] = {}

    async def add_new(self, creator_id: str, creator_name: str, new_videos: list[NewVideo]) -> int:
        self.without_transcript += [
            VideoRecord(
                id=new_video.id,
                title=new_video.title,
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


class FakeExtractionService:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.may_finish = asyncio.Event()
        self.may_finish.set()

    async def read_new(self) -> ReadCount:
        self.started.set()
        await self.may_finish.wait()
        return ReadCount(read=1, failed=1)


def _build_channel_watcher(
    followed: list[CreatorRecord], fake_extraction_service: FakeExtractionService
) -> tuple[ChannelWatcher, FakeVideoRepository]:
    fake_video_repository = FakeVideoRepository()
    channel_watcher = ChannelWatcher(
        cast(YoutubeClient, FakeYoutubeClient()),
        cast(CreatorRepository, FakeCreatorRepository(followed)),
        cast(VideoRepository, fake_video_repository),
        cast(ExtractionService, fake_extraction_service),
        caption_pause=timedelta(0),
    )
    return channel_watcher, fake_video_repository


def test_check_reports_what_it_did() -> None:
    channel_watcher, fake_video_repository = _build_channel_watcher(
        [CreatorRecord(id="UC1", name="One"), CreatorRecord(id="UC2", name="Two")], FakeExtractionService()
    )

    check_report = asyncio.run(channel_watcher.check_once())

    assert check_report == CheckReport(channels=2, new_videos=2, transcripts=2, read=1, failed=1)
    assert set(fake_video_repository.transcripts) == {"video of UC1", "video of UC2"}


def test_second_check_is_refused_while_one_runs() -> None:
    async def run() -> None:
        fake_extraction_service = FakeExtractionService()
        fake_extraction_service.may_finish.clear()
        channel_watcher, _ = _build_channel_watcher([], fake_extraction_service)
        first = asyncio.create_task(channel_watcher.check_once())
        async with asyncio.timeout(5):
            await fake_extraction_service.started.wait()
            with pytest.raises(CheckRunningError):
                await channel_watcher.check_once()
            fake_extraction_service.may_finish.set()
            await first
        # free again once the first is done
        await channel_watcher.check_once()

    asyncio.run(run())


def test_follow_saves_the_channel_without_checking_it() -> None:
    fake_creator_repository = FakeCreatorRepository([])
    channel_service = ChannelService(
        cast(YoutubeClient, FakeYoutubeClient()), cast(CreatorRepository, fake_creator_repository)
    )

    creator_record = asyncio.run(channel_service.follow("@new"))

    assert creator_record == CreatorRecord(id="id of @new", name="name of id of @new")
    assert fake_creator_repository.followed == [creator_record]
