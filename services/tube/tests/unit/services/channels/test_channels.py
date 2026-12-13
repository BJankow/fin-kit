import asyncio
from datetime import timedelta
from typing import cast

from tube.clients.youtube import ChannelFeed, YoutubeClient
from tube.repositories.creators import CreatorRecord, CreatorRepository
from tube.repositories.videos import NewVideo, VideoRecord, VideoRepository
from tube.services.channels import ChannelService, ChannelWatcher
from tube.services.extractions import ExtractionService


class FakeYoutubeClient:
    async def find_channel_id(self, channel_link: str) -> str:
        return f"id of {channel_link}"

    async def fetch_feed(self, channel_id: str) -> ChannelFeed:
        return ChannelFeed(channel_id=channel_id, name=f"name of {channel_id}", videos=[])


class FakeCreatorRepository:
    def __init__(self) -> None:
        self.followed: list[CreatorRecord] = []

    async def list_followed(self) -> list[CreatorRecord]:
        return self.followed

    async def follow(self, creator_record: CreatorRecord) -> None:
        self.followed.append(creator_record)


class FakeVideoRepository:
    def __init__(self) -> None:
        self.checked: list[str] = []

    async def add_new(self, creator_id: str, creator_name: str, new_videos: list[NewVideo]) -> int:
        self.checked.append(creator_id)
        return 0

    async def list_without_transcript(self, found_within: timedelta) -> list[VideoRecord]:
        return []


class FakeExtractionService:
    def __init__(self) -> None:
        self.check_done = asyncio.Event()

    async def read_new(self) -> None:
        self.check_done.set()


def test_new_channel_is_checked_without_waiting_for_the_next_interval() -> None:
    async def run() -> None:
        youtube_client = cast(YoutubeClient, FakeYoutubeClient())
        creator_repository = cast(CreatorRepository, FakeCreatorRepository())
        fake_video_repository, fake_extraction_service = FakeVideoRepository(), FakeExtractionService()
        channel_watcher = ChannelWatcher(
            youtube_client,
            creator_repository,
            cast(VideoRepository, fake_video_repository),
            cast(ExtractionService, fake_extraction_service),
            poll_interval=timedelta(hours=1),
        )
        channel_service = ChannelService(youtube_client, creator_repository, channel_watcher)
        watching = asyncio.create_task(channel_watcher.run())
        try:
            async with asyncio.timeout(5):
                await fake_extraction_service.check_done.wait()
                assert fake_video_repository.checked == []
                fake_extraction_service.check_done.clear()
                creator_record = await channel_service.follow("@new")
                await fake_extraction_service.check_done.wait()
        finally:
            watching.cancel()
        assert creator_record == CreatorRecord(id="id of @new", name="name of id of @new")
        assert fake_video_repository.checked == ["id of @new"]

    asyncio.run(run())
