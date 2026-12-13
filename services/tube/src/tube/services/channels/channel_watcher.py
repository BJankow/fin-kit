import asyncio
from contextlib import suppress
from datetime import timedelta

from tube.clients.llm import LlmUnavailableError
from tube.clients.youtube import ChannelNotFoundError, YoutubeClient, YoutubeUnavailableError
from tube.logger import Logger
from tube.repositories.creators import CreatorRepository
from tube.repositories.videos import NewVideo, VideoRepository
from tube.services.extractions import ExtractionService

logger = Logger(__name__)


class ChannelWatcher:
    """Finds new videos, downloads their captions and has them read."""

    _keep_trying_captions = timedelta(days=7)

    def __init__(
        self,
        youtube_client: YoutubeClient,
        creator_repository: CreatorRepository,
        video_repository: VideoRepository,
        extraction_service: ExtractionService,
        poll_interval: timedelta,
        caption_pause: timedelta = timedelta(seconds=5),
    ) -> None:
        """Create the watcher.

        :param youtube_client: reads the feeds and captions.
        :param creator_repository: holds the list of followed channels.
        :param video_repository: holds the videos.
        :param extraction_service: has them read.
        :param poll_interval: time between two checks.
        :param caption_pause: time between two caption downloads, so YouTube does not block us.
        """
        self._youtube_client = youtube_client
        self._creator_repository = creator_repository
        self._video_repository = video_repository
        self._extraction_service = extraction_service
        self._poll_interval = poll_interval
        self._caption_pause = caption_pause
        self._check_asked_for = asyncio.Event()

    def check_soon(self) -> None:
        """Ask for a check now, or right after the running one, instead of at the next interval."""
        self._check_asked_for.set()

    async def run(self) -> None:
        """Check for new videos until cancelled."""
        while True:
            # before the check: one asked for during it must still follow
            self._check_asked_for.clear()
            try:
                await self.check_once()
            except Exception:
                # an unexpected error must not end the loop: the next check may work
                logger.exception("Check failed")
            with suppress(TimeoutError):
                await asyncio.wait_for(self._check_asked_for.wait(), self._poll_interval.total_seconds())

    async def check_once(self) -> None:
        """Check every followed channel once and read what is new."""
        for creator_record in await self._creator_repository.list_followed():
            await self._find_videos(creator_record.id)
        await self._download_transcripts()
        try:
            await self._extraction_service.read_new()
        except LlmUnavailableError as error:
            logger.warning("The LLM could not be asked, trying again at the next check: %s", error)

    async def _find_videos(self, channel_id: str) -> None:
        try:
            channel_feed = await self._youtube_client.fetch_feed(channel_id)
        except (ChannelNotFoundError, YoutubeUnavailableError) as error:
            logger.warning("Could not check channel %s: %r", channel_id, error)
            return
        added = await self._video_repository.add_new(
            channel_id,
            channel_feed.name,
            [NewVideo.model_validate(feed_video, from_attributes=True) for feed_video in channel_feed.videos],
        )
        logger.info("%s: %s new videos", channel_feed.name, added)

    async def _download_transcripts(self) -> None:
        for video_record in await self._video_repository.list_without_transcript(self._keep_trying_captions):
            try:
                transcript = await self._youtube_client.fetch_transcript(video_record.id)
            except YoutubeUnavailableError as error:
                logger.warning("No transcript yet: %s", error)
            else:
                await self._video_repository.save_transcript(video_record.id, transcript)
                logger.info("Saved the transcript of %s: %s lines", video_record.id, len(transcript))
            await asyncio.sleep(self._caption_pause.total_seconds())
