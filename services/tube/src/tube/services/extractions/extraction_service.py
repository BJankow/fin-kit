import asyncio

from tube.clients.llm import ExtractionFailedError, LlmClient, VideoText
from tube.logger import Logger
from tube.repositories.extractions import ExtractionRepository, Producer
from tube.repositories.videos import VideoRecord, VideoRepository

from .insight_checker import InsightChecker
from .schemas import ReadCount

logger = Logger(__name__)


class ExtractionService:
    """Has the LLM read videos and stores what it found."""

    _max_failures = 3

    def __init__(
        self,
        llm_client: LlmClient,
        insight_checker: InsightChecker,
        video_repository: VideoRepository,
        extraction_repository: ExtractionRepository,
        producer: Producer,
    ) -> None:
        """Create the service.

        :param llm_client: reads the transcripts.
        :param insight_checker: checks the quotes.
        :param video_repository: holds the transcripts.
        :param extraction_repository: takes the results.
        :param producer: version of the repo, saved with every result.
        """
        self._llm_client = llm_client
        self._insight_checker = insight_checker
        self._video_repository = video_repository
        self._extraction_repository = extraction_repository
        self._producer = producer
        # a rerun asked for over HTTP and the watcher must not read the same video twice at once
        self._lock = asyncio.Lock()

    async def read_new(self) -> ReadCount:
        """Read every video of a followed channel that has a transcript and was never read. Outdated results are left alone.

        :returns: how many were read and how many failed.
        :raises LlmUnavailableError: when the LLM could not be asked; the rest waits for the next time.
        """
        read_count = ReadCount(read=0, failed=0)
        async with self._lock:
            for video_record in await self._video_repository.list_never_read(
                self._producer.fingerprint, self._max_failures
            ):
                # asked again before each one: reading the whole list takes long, and removing a channel must stop paying
                if not await self._video_repository.is_followed(video_record.id):
                    continue
                try:
                    await self._read(video_record)
                except ExtractionFailedError as error:
                    logger.warning("Could not read %s: %s", video_record.id, error)
                    read_count.failed += 1
                else:
                    read_count.read += 1
        return read_count

    async def reread(self, video_record: VideoRecord) -> None:
        """Read a video again. The new result becomes the current one, the old one stays stored.

        :param video_record: the video, with its transcript.
        :raises LlmUnavailableError: when the LLM could not be asked.
        :raises ExtractionFailedError: when it gave no usable answer.
        """
        async with self._lock:
            await self._read(video_record)

    async def _read(self, video_record: VideoRecord) -> None:
        transcript = video_record.transcript or []
        video_text = VideoText(
            title=video_record.title,
            creator_name=video_record.creator_name,
            published_on=video_record.published_at.date(),
            transcript=" ".join(line.text for line in transcript),
        )
        try:
            llm_reply = await self._llm_client.read_video(video_text)
        except ExtractionFailedError as error:
            await self._extraction_repository.save_failed(video_record.id, self._producer, str(error))
            raise
        checked_insight = self._insight_checker.check(llm_reply.insight_draft, transcript)
        await self._extraction_repository.save_done(
            video_id=video_record.id,
            producer=self._producer,
            model_returned=llm_reply.model_returned,
            insight=checked_insight.insight,
            quotes_total=checked_insight.quotes_total,
            rejected_quotes=checked_insight.rejected_quotes,
        )
        logger.info(
            "Read %s: %s companies, %s of %s quotes rejected",
            video_record.id,
            len(checked_insight.insight.companies),
            len(checked_insight.rejected_quotes),
            checked_insight.quotes_total,
        )
