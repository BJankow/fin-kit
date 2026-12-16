import asyncio
from datetime import UTC, date, datetime, time, timedelta

from tube.clients.youtube import ChannelNotFoundError, ListedVideo, YoutubeClient, YoutubeUnavailableError
from tube.logger import Logger
from tube.repositories.creators import CreatorRecord, CreatorRepository
from tube.repositories.videos import NewVideo, VideoRepository

from .exceptions import ChannelNotFollowedError, DiscoveryRunningError
from .schemas import DiscoveryPreview, DiscoveryReport

logger = Logger(__name__)

# YouTube's "3 days ago" is close; still look a few days around the span
_MIN_MARGIN = timedelta(days=7)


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

    async def preview_span(self, channel_id: str, published_from: date, published_to: date) -> DiscoveryPreview:
        """Say about how many of a channel's videos a date span holds, saving nothing.

        :param channel_id: YouTube channel ID of a followed channel.
        :param published_from: first day of the span.
        :param published_to: last day of the span.
        :returns: about how many videos, and how many of them are stored already.
        :raises ChannelNotFollowedError: when the channel is not followed.
        :raises YoutubeUnavailableError: when YouTube cannot be asked.
        """
        await self._find_followed(channel_id)
        start, end = _day_start(published_from), _day_start(published_to + timedelta(days=1))
        listed_videos = [
            listed_video
            for listed_video in await self._youtube_client.list_videos(channel_id, start)
            if listed_video.approximate_published_at < end
        ]
        stored = await self._video_repository.list_stored_ids([listed_video.id for listed_video in listed_videos])
        return DiscoveryPreview(listed=len(listed_videos), stored=len(stored))

    async def discover_span(self, channel_id: str, published_from: date, published_to: date) -> DiscoveryReport:
        """Discover a channel's videos of a date span, then download the captions of every video without them.

        .. note:: Each video's page is read for its exact date, one at a time, so a month takes a few minutes.

        :param channel_id: YouTube channel ID of a followed channel.
        :param published_from: first day of the span.
        :param published_to: last day of the span.
        :returns: what the discovery did.
        :raises ChannelNotFollowedError: when the channel is not followed.
        :raises DiscoveryRunningError: when another discovery is still running.
        :raises YoutubeUnavailableError: when YouTube cannot be asked.
        """
        creator_record = await self._find_followed(channel_id)
        if self._lock.locked():
            raise DiscoveryRunningError
        async with self._lock:
            start, end = _day_start(published_from), _day_start(published_to + timedelta(days=1))
            candidates = await self._list_candidates(channel_id, start, end)
            stored = await self._video_repository.list_stored_ids([listed_video.id for listed_video in candidates])
            new_videos = []
            for listed_video in candidates:
                if listed_video.id in stored:
                    continue
                try:
                    feed_video = await self._youtube_client.fetch_video(listed_video.id)
                except YoutubeUnavailableError as error:
                    logger.warning("Could not read video %s: %r", listed_video.id, error)
                else:
                    if start <= feed_video.published_at < end:
                        new_videos.append(NewVideo.model_validate(feed_video, from_attributes=True))
                await asyncio.sleep(self._caption_pause.total_seconds())
            added = await self._video_repository.add_new(channel_id, creator_record.name, new_videos)
            logger.info(
                "%s: %s videos discovered from %s to %s", creator_record.name, added, published_from, published_to
            )
            transcripts = await self._download_transcripts()
        return DiscoveryReport(channels=1, new_videos=added, transcripts=transcripts, icons=0)

    async def _list_candidates(self, channel_id: str, start: datetime, end: datetime) -> list[ListedVideo]:
        # YouTube's "2 months ago" is half a month off either way, "1 year ago" half a year: look
        # further than the span by half the age, and let each video's exact date decide
        now = datetime.now(UTC)
        listed_videos = await self._youtube_client.list_videos(channel_id, start - max(_MIN_MARGIN, (now - start) / 2))
        newest_kept = end + max(_MIN_MARGIN, (now - end) / 2)
        return [listed_video for listed_video in listed_videos if listed_video.approximate_published_at < newest_kept]

    async def _find_followed(self, channel_id: str) -> CreatorRecord:
        for creator_record in await self._creator_repository.list_followed():
            if creator_record.id == channel_id:
                return creator_record
        raise ChannelNotFollowedError(channel_id)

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


def _day_start(day: date) -> datetime:
    # days in UTC: a video at 23:30 in Warsaw counts for the next day, close enough for a span
    return datetime.combine(day, time(), UTC)
