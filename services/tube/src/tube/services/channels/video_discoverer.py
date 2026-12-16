import asyncio
from datetime import UTC, datetime, timedelta

from tube.clients.youtube import ChannelNotFoundError, YoutubeClient, YoutubeUnavailableError
from tube.logger import Logger
from tube.repositories.creators import CreatorRepository
from tube.repositories.videos import NewVideo, VideoRepository

from .exceptions import DiscoveryRunningError
from .schemas import DiscoveryReport

logger = Logger(__name__)


class VideoDiscoverer:
    """Finds new videos and downloads their captions, once per call.

    It has no timer of its own: Windmill's job f/jobs/discover_videos decides when, so every discovery
    shows up among its runs. Processing them is a reader's job, run by Windmill's f/jobs/process_videos.
    """

    _keep_trying_captions = timedelta(days=7)
    # a channel changes its picture rarely; a day late is fine, and a failed lookup retries at the next discovery
    _icon_age = timedelta(days=1)

    def __init__(
        self,
        youtube_client: YoutubeClient,
        creator_repository: CreatorRepository,
        video_repository: VideoRepository,
        caption_pause: timedelta = timedelta(seconds=5),
    ) -> None:
        """Create the discoverer.

        :param youtube_client: reads the feeds and captions.
        :param creator_repository: holds the list of followed channels.
        :param video_repository: holds the videos.
        :param caption_pause: time between two caption downloads, so YouTube does not block us.
        """
        self._youtube_client = youtube_client
        self._creator_repository = creator_repository
        self._video_repository = video_repository
        self._caption_pause = caption_pause
        self._lock = asyncio.Lock()

    async def discover_once(self) -> DiscoveryReport:
        """Discover each followed channel's new videos once and download their captions.

        :returns: what the discovery did.
        :raises DiscoveryRunningError: when another discovery is still running.
        """
        # refused, not queued: a second caller waiting here would only repeat the same discovery
        if self._lock.locked():
            raise DiscoveryRunningError
        async with self._lock:
            creator_records = await self._creator_repository.list_followed()
            new_videos = 0
            for creator_record in creator_records:
                new_videos += await self._find_videos(creator_record.id)
            transcripts = await self._download_transcripts()
            icons = await self._refresh_icons()
        return DiscoveryReport(
            channels=len(creator_records), new_videos=new_videos, transcripts=transcripts, icons=icons
        )

    async def _find_videos(self, channel_id: str) -> int:
        try:
            channel_feed = await self._youtube_client.fetch_feed(channel_id)
        except (ChannelNotFoundError, YoutubeUnavailableError) as error:
            logger.warning("Could not read the feed of channel %s: %r", channel_id, error)
            return 0
        added = await self._video_repository.add_new(
            channel_id,
            channel_feed.name,
            [NewVideo.model_validate(feed_video, from_attributes=True) for feed_video in channel_feed.videos],
        )
        logger.info("%s: %s new videos", channel_feed.name, added)
        return added

    async def _refresh_icons(self) -> int:
        refreshed = 0
        for channel_id in await self._creator_repository.list_icons_due(datetime.now(UTC) - self._icon_age):
            try:
                icon_url = await self._youtube_client.fetch_icon_url(channel_id)
            except (ChannelNotFoundError, YoutubeUnavailableError) as error:
                logger.warning("Could not look up the picture of %s: %r", channel_id, error)
            else:
                await self._creator_repository.save_icon(channel_id, icon_url)
                refreshed += 1
        return refreshed

    async def _download_transcripts(self) -> int:
        saved = 0
        for video_record in await self._video_repository.list_without_transcript(self._keep_trying_captions):
            try:
                transcript = await self._youtube_client.fetch_transcript(video_record.id)
            except YoutubeUnavailableError as error:
                logger.warning("No transcript yet: %s", error)
            else:
                await self._video_repository.save_transcript(video_record.id, transcript)
                logger.info("Saved the transcript of %s: %s lines", video_record.id, len(transcript))
                saved += 1
            await asyncio.sleep(self._caption_pause.total_seconds())
        return saved
