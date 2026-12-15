from tube.clients.llm import InsightDraft
from tube.repositories.extractions import CompanyRecord, ExtractionRepository, MentionRecord
from tube.repositories.videos import VideoRecord, VideoRepository
from tube.services.extractions import CheckedInsight, ExtractionService, Reader

from .exceptions import TranscriptMissingError, VideoNotFoundError
from .schemas import VideoInsight, VideoTranscript


class VideoService:
    """Answers questions about videos and companies."""

    def __init__(
        self,
        video_repository: VideoRepository,
        extraction_repository: ExtractionRepository,
        extraction_service: ExtractionService,
        fingerprint: str,
    ) -> None:
        """Create the service.

        :param video_repository: holds the videos.
        :param extraction_repository: holds the results.
        :param extraction_service: reads a video again on request.
        :param fingerprint: current version of what shapes a result.
        """
        self._video_repository = video_repository
        self._extraction_repository = extraction_repository
        self._extraction_service = extraction_service
        self._fingerprint = fingerprint

    async def list_recent(self, limit: int) -> list[VideoInsight]:
        """List the newest videos with their results.

        :param limit: how many at most.
        :returns: videos, newest first.
        """
        return await self._add_extractions(await self._video_repository.list_recent(limit))

    async def list_mentions(self, company_key: str) -> list[MentionRecord]:
        """List everything said about a company.

        :param company_key: ticker, or name when it has none, in any case.
        :returns: mentions, newest first.
        """
        return await self._extraction_repository.list_mentions(
            company_key.upper()
        ) or await self._extraction_repository.list_mentions(company_key.casefold())

    async def list_companies(self) -> list[CompanyRecord]:
        """List every company mentioned in a current result.

        :returns: companies, the most mentioned first.
        """
        return await self._extraction_repository.list_companies()

    async def reread(self, video_id: str) -> VideoInsight:
        """Have the LLM read a video again.

        :param video_id: YouTube video ID.
        :returns: the video with its new result.
        :raises VideoNotFoundError: when the video is not stored.
        :raises TranscriptMissingError: when it has no transcript yet.
        """
        video_record = await self._find_with_transcript(video_id)
        await self._extraction_service.reread(video_record)
        return (await self._add_extractions([video_record]))[0]

    async def list_waiting(self, fingerprint: str) -> list[VideoTranscript]:
        """List videos waiting to be read, with their transcripts as text.

        :param fingerprint: version of the reader; videos it failed on too often are left out.
        :returns: videos, newest first.
        """
        return [
            self._to_video_transcript(video_record)
            for video_record in await self._extraction_service.list_waiting(fingerprint)
        ]

    async def get_transcript(self, video_id: str) -> VideoTranscript:
        """Give one video with its transcript as text, read or not.

        :param video_id: YouTube video ID.
        :returns: the video.
        :raises VideoNotFoundError: when the video is not stored.
        :raises TranscriptMissingError: when it has no transcript yet.
        """
        return self._to_video_transcript(await self._find_with_transcript(video_id))

    async def save_extraction(
        self, video_id: str, reader: Reader, model_returned: str, insight_draft: InsightDraft
    ) -> CheckedInsight:
        """Check the quotes of a reading made outside Tube and store it as the video's current result.

        :param video_id: YouTube video ID.
        :param reader: who read it.
        :param model_returned: model name the provider's answer gave.
        :param insight_draft: the reader's answer.
        :returns: what was stored and which quotes were rejected.
        :raises VideoNotFoundError: when the video is not stored.
        :raises TranscriptMissingError: when it has no transcript to check the quotes against.
        """
        video_record = await self._find_with_transcript(video_id)
        return await self._extraction_service.save_reading(video_record, reader, model_returned, insight_draft)

    async def save_failure(self, video_id: str, reader: Reader, error: str) -> None:
        """Store a reading made outside Tube that gave no usable answer.

        :param video_id: YouTube video ID.
        :param reader: who tried to read it.
        :param error: what went wrong.
        :raises VideoNotFoundError: when the video is not stored.
        """
        video_record = await self._video_repository.find(video_id)
        if video_record is None:
            raise VideoNotFoundError(video_id)
        await self._extraction_service.save_failure(video_record, reader, error)

    @staticmethod
    def _to_video_transcript(video_record: VideoRecord) -> VideoTranscript:
        return VideoTranscript(
            id=video_record.id,
            title=video_record.title,
            creator_name=video_record.creator_name,
            published_on=video_record.published_at.date(),
            transcript=" ".join(line.text for line in video_record.transcript or []),
        )

    async def _find_with_transcript(self, video_id: str) -> VideoRecord:
        video_record = await self._video_repository.find(video_id)
        if video_record is None:
            raise VideoNotFoundError(video_id)
        if video_record.transcript is None:
            raise TranscriptMissingError(video_id)
        return video_record

    async def _add_extractions(self, video_records: list[VideoRecord]) -> list[VideoInsight]:
        extractions = await self._extraction_repository.find_shown([video_record.id for video_record in video_records])
        video_insights = []
        for video_record in video_records:
            extraction = extractions.get(video_record.id)
            video_insights.append(
                VideoInsight(
                    id=video_record.id,
                    title=video_record.title,
                    creator_name=video_record.creator_name,
                    published_at=video_record.published_at,
                    has_transcript=video_record.transcript is not None,
                    extraction=extraction,
                    is_outdated=extraction is not None and extraction.producer.fingerprint != self._fingerprint,
                )
            )
        return video_insights
