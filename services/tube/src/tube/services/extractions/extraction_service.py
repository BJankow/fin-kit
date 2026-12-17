import hashlib
import json
from datetime import UTC, datetime, timedelta

from tube.enums import WaitingScope
from tube.logger import Logger
from tube.repositories.extractions import ExtractionRepository, Producer
from tube.repositories.videos import VideoRecord, VideoRepository
from tube.schemas import InsightDraft

from .extraction_schema import build_extraction_schema
from .insight_checker import InsightChecker
from .schemas import CheckedInsight, QueuedVideo, Reader, WaitingCount

logger = Logger(__name__)


class ExtractionService:
    """Stores what readers outside Tube found in videos, keeping only what the transcript supports."""

    _max_failures = 3
    # a video this new is processed on schedule; an older one waits until someone asks
    _new_for = timedelta(days=7)

    def __init__(
        self,
        insight_checker: InsightChecker,
        video_repository: VideoRepository,
        extraction_repository: ExtractionRepository,
        git_commit: str,
        has_uncommitted_changes: bool,
    ) -> None:
        """Create the service.

        :param insight_checker: checks the quotes.
        :param video_repository: holds the transcripts.
        :param extraction_repository: takes the results.
        :param git_commit: commit Tube was built from, saved with every result.
        :param has_uncommitted_changes: whether that build had changes outside the commit.
        """
        self._insight_checker = insight_checker
        self._video_repository = video_repository
        self._extraction_repository = extraction_repository
        self._git_commit = git_commit
        self._has_uncommitted_changes = has_uncommitted_changes
        schema = json.dumps(build_extraction_schema())
        self._schema_tag = f"schema:{hashlib.sha256(schema.encode()).hexdigest()[:12]}"

    async def list_waiting(self, fingerprint: str, waiting_scope: WaitingScope) -> list[VideoRecord]:
        """List videos waiting to be processed, newest first.

        :param fingerprint: version of the reader; videos it failed on too often are left out.
        :param waiting_scope: only the new ones, those on hold too, or those whose result is outdated.
        :returns: videos of followed channels that have a transcript and were never processed; for
            outdated, those processed with an older form instead.
        """
        if waiting_scope == WaitingScope.OUTDATED:
            return await self._video_repository.list_outdated(
                self._schema_tag, self._tag(fingerprint), self._max_failures
            )
        published_after = self._new_since() if waiting_scope == WaitingScope.NEW else None
        return await self._video_repository.list_never_read(self._tag(fingerprint), self._max_failures, published_after)

    async def list_queue(self) -> list[QueuedVideo]:
        """List the videos waiting to be processed, in the order processing takes them.

        :returns: the videos, newest first, each new or on hold; those a reader gave up on are left out.
        """
        new_since = self._new_since()
        return [
            QueuedVideo(**unprocessed_video.model_dump(), is_new=unprocessed_video.published_at >= new_since)
            for unprocessed_video in await self._video_repository.list_unprocessed(self._max_failures)
        ]

    async def count_waiting(self) -> WaitingCount:
        """Count the videos waiting to be processed.

        :returns: how many are new and how many on hold; those a reader gave up on are left out.
        """
        return WaitingCount.of(await self.list_queue())

    async def count_outdated(self) -> int:
        """Count the videos whose current result was made with an older form.

        :returns: how many; those a reader of this form gave up on are left out.
        """
        return await self._video_repository.count_outdated(self._schema_tag, self._max_failures)

    def _new_since(self) -> datetime:
        return datetime.now(UTC) - self._new_for

    async def save_extraction(
        self, video_record: VideoRecord, reader: Reader, model_returned: str, insight_draft: InsightDraft
    ) -> CheckedInsight:
        """Check the quotes of a reading and store it as the video's current result.

        :param video_record: the video, with its transcript.
        :param reader: who read it.
        :param model_returned: model name the provider's answer gave.
        :param insight_draft: the reader's answer.
        :returns: what was stored and which quotes were rejected.
        """
        checked_insight = self._insight_checker.check(insight_draft, video_record.transcript or [])
        await self._extraction_repository.save_done(
            video_id=video_record.id,
            producer=self._producer_of(reader),
            model_returned=model_returned,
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
        return checked_insight

    async def save_failure(self, video_record: VideoRecord, reader: Reader, error: str) -> None:
        """Store a reading that gave no usable answer.

        :param video_record: the video.
        :param reader: who tried to read it.
        :param error: what went wrong.
        """
        await self._extraction_repository.save_failed(video_record.id, self._producer_of(reader), error)

    def is_outdated(self, producer: Producer) -> bool:
        """Say whether a result was made with a form other than the one Tube serves now.

        :param producer: what made the result.
        :returns: true for an older form, and for results made before Tube stopped calling the model.
        """
        return not producer.fingerprint.endswith(f" {self._schema_tag}")

    def _tag(self, fingerprint: str) -> str:
        # Tube adds its form's version itself: a reader cannot leave it out, and a new form gets new attempts
        return f"{fingerprint} {self._schema_tag}"

    def _producer_of(self, reader: Reader) -> Producer:
        # Tube's own commit: its quote check shaped what is stored
        return Producer(
            provider=reader.provider,
            model_requested=reader.model_requested,
            git_commit=self._git_commit,
            has_uncommitted_changes=self._has_uncommitted_changes,
            fingerprint=self._tag(reader.fingerprint),
        )
