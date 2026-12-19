from datetime import UTC, datetime

from tube.enums import CompanyOrder, Period, WaitingScope
from tube.repositories.company_profiles import CompanyProfileRecord, CompanyProfileRepository
from tube.repositories.extractions import CompanyRecord, ExtractionRepository, MentionRecord
from tube.repositories.videos import VideoRecord, VideoRepository
from tube.schemas import InsightDraft
from tube.services.extractions import CheckedInsight, ExtractionService, Reader, WaitingCount

from .build_spelling_map import build_spelling_map
from .exceptions import TranscriptMissingError, VideoNotFoundError
from .schemas import CompanyList, VideoInsight, VideoTranscript


class VideoService:
    """Answers questions about videos and companies."""

    def __init__(
        self,
        video_repository: VideoRepository,
        extraction_repository: ExtractionRepository,
        company_profile_repository: CompanyProfileRepository,
        extraction_service: ExtractionService,
    ) -> None:
        """Create the service.

        :param video_repository: holds the videos.
        :param extraction_repository: holds the results.
        :param company_profile_repository: holds what stock market data says about the companies.
        :param extraction_service: stores what readers found and says which results are outdated.
        """
        self._video_repository = video_repository
        self._extraction_repository = extraction_repository
        self._company_profile_repository = company_profile_repository
        self._extraction_service = extraction_service

    async def list_recent(self, limit: int, creator_id: str | None = None) -> list[VideoInsight]:
        """List the newest videos with their results.

        :param limit: how many at most.
        :param creator_id: YouTube channel ID to list only its videos; None lists every channel's.
        :returns: videos, newest first.
        """
        return await self._add_extractions(await self._video_repository.list_recent(limit, creator_id))

    async def find_listing(self, company_key: str) -> CompanyProfileRecord | None:
        """Find the stock listing that confirmed a company.

        :param company_key: the listing's ticker, or a key as readers wrote it.
        :returns: the listing's profile, or None when none confirmed it.
        """
        by_symbol = await self._company_profile_repository.find_by_symbols([company_key.upper()])
        by_key = await self._company_profile_repository.find_by_keys([company_key.upper(), company_key.casefold()])
        return next(iter([*by_symbol.values(), *by_key.values()]), None)

    async def list_mentions(self, company_key: str) -> list[MentionRecord]:
        """List everything said about a company.

        :param company_key: the listing's ticker, or a spelling's key (its lower-case name), in any case.
        :returns: mentions, newest first.
        """
        return await self._extraction_repository.list_mentions(
            company_key.upper()
        ) or await self._extraction_repository.list_mentions(company_key.casefold())

    async def list_companies(
        self, period: Period = Period.ALL, company_order: CompanyOrder = CompanyOrder.VIDEOS, find: str = ""
    ) -> CompanyList:
        """List every company mentioned in a current result that a stock listing confirmed.

        :param period: counts only videos published within it, up to now.
        :param company_order: how to sort them.
        :param find: words that must all be in the name or ticker, in any case; empty keeps every company.
        :returns: the companies, and how many unconfirmed ones were left out.
        """
        published_after = None if period.length is None else datetime.now(UTC) - period.length
        words = find.casefold().split()
        company_records = await self._extraction_repository.list_companies(published_after)
        company_profiles = await self._company_profile_repository.find_by_symbols(
            [company_record.key for company_record in company_records]
        )
        opinions = await self._extraction_repository.list_opinions(published_after)
        company_records = [
            company_record.model_copy(
                update={
                    "profile": company_profiles.get(company_record.key),
                    "opinions": opinions.get(company_record.key, []),
                }
            )
            for company_record in company_records
        ]
        company_records = [
            company_record
            for company_record in company_records
            if all(word in _findable(company_record) for word in words)
        ]
        return CompanyList(
            companies=sorted(
                company_records, key=_SORT_KEYS[company_order], reverse=company_order != CompanyOrder.NAME
            ),
            unconfirmed=await self._extraction_repository.list_unconfirmed(published_after),
        )

    async def list_waiting(self, fingerprint: str, waiting_scope: WaitingScope) -> list[VideoTranscript]:
        """List videos waiting to be processed, with their transcripts as text.

        :param fingerprint: version of the reader; videos it failed on too often are left out.
        :param waiting_scope: only the new ones, those on hold too, or those whose result is outdated.
        :returns: videos, newest first.
        """
        return [
            self._to_video_transcript(video_record)
            for video_record in await self._extraction_service.list_waiting(fingerprint, waiting_scope)
        ]

    async def count_waiting(self) -> WaitingCount:
        """Count the videos waiting to be processed.

        :returns: how many are new and how many on hold.
        """
        return await self._extraction_service.count_waiting()

    async def claim(
        self, job_id: str, fingerprint: str, waiting_scope: WaitingScope, video_id: str | None
    ) -> VideoTranscript | None:
        """Hand a job the next video to read, or the one it names, and hold it for that job until it is saved.

        :param job_id: the job that reads it.
        :param fingerprint: version of the reader; videos it failed on too often are left out.
        :param waiting_scope: only the new ones, those on hold too, or those whose result is outdated.
        :param video_id: this one video, read before or not; None for the next waiting one.
        :returns: the video with its transcript as text, or None when no free one waits.
        """
        if video_id:
            video_record = await self._extraction_service.claim(job_id, video_id)
        else:
            video_record = await self._extraction_service.claim_next(job_id, fingerprint, waiting_scope)
        return None if video_record is None else self._to_video_transcript(video_record)

    async def list_claimed(self) -> dict[str, str]:
        """List the videos jobs hold now.

        :returns: the job holding each, by video ID.
        """
        return await self._extraction_service.list_claimed()

    async def get_transcript(self, video_id: str) -> VideoTranscript:
        """Give one video with its transcript as text, read or not.

        :param video_id: YouTube video ID.
        :returns: the video.
        :raises VideoNotFoundError: when the video is not stored.
        :raises TranscriptMissingError: when it has no transcript yet.
        """
        return self._to_video_transcript(await self._find_with_transcript(video_id))

    async def save_extraction(
        self,
        video_id: str,
        reader: Reader,
        model_returned: str,
        insight_draft: InsightDraft,
        duration_ms: int | None = None,
        job_id: str | None = None,
    ) -> CheckedInsight:
        """Check the quotes of a reading made outside Tube and store it as the video's current result.

        :param video_id: YouTube video ID.
        :param reader: who read it.
        :param model_returned: model name the provider's answer gave.
        :param insight_draft: the reader's answer.
        :param duration_ms: how long the model took; None when unknown.
        :param job_id: the Windmill run that read it; None when unknown.
        :returns: what was stored and which quotes were rejected.
        :raises VideoNotFoundError: when the video is not stored.
        :raises TranscriptMissingError: when it has no transcript to check the quotes against.
        """
        video_record = await self._find_with_transcript(video_id)
        return await self._extraction_service.save_extraction(
            video_record, reader, model_returned, insight_draft, duration_ms, job_id
        )

    async def save_failure(self, video_id: str, reader: Reader, error: str, job_id: str | None = None) -> None:
        """Store a reading made outside Tube that gave no usable answer.

        :param video_id: YouTube video ID.
        :param reader: who tried to read it.
        :param error: what went wrong.
        :param job_id: the Windmill run that tried; None when unknown.
        :raises VideoNotFoundError: when the video is not stored.
        """
        video_record = await self._video_repository.find(video_id)
        if video_record is None:
            raise VideoNotFoundError(video_id)
        await self._extraction_service.save_failure(video_record, reader, error, job_id)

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
        company_keys = {
            company.key
            for extraction in extractions.values()
            if extraction.insight
            for company in extraction.insight.companies
        }
        listings = await self._company_profile_repository.find_by_keys(sorted(company_keys))
        video_insights = []
        for video_record in video_records:
            extraction = extractions.get(video_record.id)
            insight = extraction.insight if extraction else None
            companies = insight.companies if insight else []
            video_listings = {company.key: listings[company.key] for company in companies if company.key in listings}
            video_insights.append(
                VideoInsight(
                    id=video_record.id,
                    title=video_record.title,
                    creator_id=video_record.creator_id,
                    creator_name=video_record.creator_name,
                    published_at=video_record.published_at,
                    has_transcript=video_record.transcript is not None,
                    extraction=extraction,
                    listings=video_listings,
                    spellings=build_spelling_map(video_listings, companies),
                    is_outdated=extraction is not None and self._extraction_service.is_outdated(extraction.producer),
                )
            )
        return video_insights


def _findable(company_record: CompanyRecord) -> str:
    profile = company_record.profile
    checked = f"{profile.name or ''} {profile.symbol or ''}" if profile else ""
    return f"{company_record.name} {company_record.ticker or ''} {company_record.key} {checked}".casefold()


# each sorts by its own value, then by the next ones, so ties keep a sensible order
_SORT_KEYS = {
    CompanyOrder.VIDEOS: lambda company: (company.videos, company.creators, company.last_mentioned_at),
    CompanyOrder.BALANCE: lambda company: (company.balance, company.creators, company.videos),
    CompanyOrder.LATEST: lambda company: (company.last_mentioned_at, company.videos),
    CompanyOrder.NAME: lambda company: company.shown_name.casefold(),
}
