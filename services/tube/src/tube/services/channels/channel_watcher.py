import asyncio
from datetime import timedelta

from tube.clients.youtube import ChannelNotFoundError, YoutubeClient, YoutubeUnavailableError
from tube.logger import Logger
from tube.repositories.creators import CreatorRepository
from tube.repositories.videos import NewVideo, VideoRepository
from tube.services.extractions import ExtractionService

from .exceptions import CheckRunningError
from .schemas import CheckReport

logger = Logger(__name__)


class ChannelWatcher:
    """Finds new videos, downloads their captions and has them read, once per call.

    It has no timer of its own: Windmill's job f/jobs/check_videos decides when, so every check
    shows up among its runs.
    """

    _keep_trying_captions = timedelta(days=7)

    def __init__(
        self,
        youtube_client: YoutubeClient,
        creator_repository: CreatorRepository,
        video_repository: VideoRepository,
        extraction_service: ExtractionService,
        caption_pause: timedelta = timedelta(seconds=5),
    ) -> None:
        """Create the watcher.

        :param youtube_client: reads the feeds and captions.
        :param creator_repository: holds the list of followed channels.
        :param video_repository: holds the videos.
        :param extraction_service: has them read.
        :param caption_pause: time between two caption downloads, so YouTube does not block us.
        """
        self._youtube_client = youtube_client
        self._creator_repository = creator_repository
        self._video_repository = video_repository
        self._extraction_service = extraction_service
        self._caption_pause = caption_pause
        self._lock = asyncio.Lock()

    async def check_once(self) -> CheckReport:
        """Check every followed channel once and read what is new.

        :returns: what the check did.
        :raises CheckRunningError: when another check is still running.
        :raises LlmUnavailableError: when the LLM could not be asked. Feeds and captions were checked
            by then, and the videos wait for the next check.
        """
        # refused, not queued: a second caller waiting here would only repeat the same check
        if self._lock.locked():
            raise CheckRunningError
        async with self._lock:
            creator_records = await self._creator_repository.list_followed()
            new_videos = 0
            for creator_record in creator_records:
                new_videos += await self._find_videos(creator_record.id)
            transcripts = await self._download_transcripts()
            read_count = await self._extraction_service.read_new()
        return CheckReport(
            channels=len(creator_records),
            new_videos=new_videos,
            transcripts=transcripts,
            read=read_count.read,
            failed=read_count.failed,
        )

    async def _find_videos(self, channel_id: str) -> int:
        try:
            channel_feed = await self._youtube_client.fetch_feed(channel_id)
        except (ChannelNotFoundError, YoutubeUnavailableError) as error:
            logger.warning("Could not check channel %s: %r", channel_id, error)
            return 0
        added = await self._video_repository.add_new(
            channel_id,
            channel_feed.name,
            [NewVideo.model_validate(feed_video, from_attributes=True) for feed_video in channel_feed.videos],
        )
        logger.info("%s: %s new videos", channel_feed.name, added)
        return added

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
