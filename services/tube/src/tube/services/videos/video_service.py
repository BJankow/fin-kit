from tube.repositories.extractions import CompanyRecord, ExtractionRepository, MentionRecord
from tube.repositories.videos import VideoRecord, VideoRepository
from tube.services.extractions import ExtractionService

from .exceptions import TranscriptMissingError, VideoNotFoundError
from .schemas import VideoInsight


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
        video_record = await self._video_repository.find(video_id)
        if video_record is None:
            raise VideoNotFoundError(video_id)
        if video_record.transcript is None:
            raise TranscriptMissingError(video_id)
        await self._extraction_service.reread(video_record)
        return (await self._add_extractions([video_record]))[0]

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
