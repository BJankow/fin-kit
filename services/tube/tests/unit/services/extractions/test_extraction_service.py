import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from tube.enums import Provider, WaitingScope
from tube.repositories.extractions import ExtractionRepository, Producer
from tube.repositories.videos import UnprocessedVideo, VideoRecord, VideoRepository
from tube.schemas import InsightDraft
from tube.services.extractions import ExtractionService, InsightChecker, Reader, WaitingCount


class FakeVideoRepository:
    def __init__(self) -> None:
        self.asked_fingerprints: list[str] = []
        self.asked_published_after: list[datetime | None] = []
        self.released: list[str] = []

    async def list_never_read(
        self, fingerprint: str, max_failures: int, published_after: datetime | None = None
    ) -> list[VideoRecord]:
        self.asked_fingerprints.append(fingerprint)
        self.asked_published_after.append(published_after)
        return []

    async def release(self, video_id: str) -> None:
        self.released.append(video_id)

    async def claim_outdated(
        self, job_id: str, lease: timedelta, form_tag: str, fingerprint: str, max_failures: int
    ) -> VideoRecord | None:
        self.claimed = (job_id, lease, "outdated", fingerprint)
        return None

    async def claim_never_read(
        self, job_id: str, lease: timedelta, fingerprint: str, max_failures: int, published_after: datetime | None
    ) -> VideoRecord | None:
        self.claimed = (job_id, lease, "never read", fingerprint)
        return None

    async def list_outdated(self, form_tag: str, fingerprint: str, max_failures: int) -> list[VideoRecord]:
        self.asked_outdated = (form_tag, fingerprint)
        return []

    async def count_outdated(self, form_tag: str, max_failures: int) -> int:
        self.counted_outdated = form_tag
        return 2

    async def list_unprocessed(self, max_failures: int) -> list[UnprocessedVideo]:
        now = datetime.now(UTC)
        return [
            UnprocessedVideo(
                id=video_id,
                title=video_id,
                creator_id="UC1",
                creator_name="Creator",
                published_at=now - age,
                is_claimed=False,
            )
            for video_id, age in [
                ("fresh", timedelta(days=1)),
                ("week old", timedelta(days=6)),
                ("old", timedelta(days=8)),
            ]
        ]


class FakeExtractionRepository:
    def __init__(self) -> None:
        self.done: list[dict[str, Any]] = []
        self.failed: list[tuple[str, str]] = []
        self.failed_producers: list[Producer] = []
        self.failed_job_ids: list[str | None] = []

    async def save_done(self, **values: Any) -> None:  # noqa: ANN401
        self.done.append(values)

    async def save_failed(self, video_id: str, producer: Producer, error: str, job_id: str | None = None) -> None:
        self.failed.append((video_id, error))
        self.failed_job_ids.append(job_id)
        self.failed_producers.append(producer)


reader = Reader(provider=Provider.LOCAL, model_requested="qwen-test", fingerprint="f/agents/video_reader@abc qwen-test")


def build_service(
    fake_extraction_repository: FakeExtractionRepository, fake_video_repository: FakeVideoRepository | None = None
) -> ExtractionService:
    return ExtractionService(
        InsightChecker(),
        cast(VideoRepository, fake_video_repository or FakeVideoRepository()),
        cast(ExtractionRepository, fake_extraction_repository),
        git_commit="tube-commit",
        has_uncommitted_changes=False,
    )


def test_reading_is_checked_and_saved_as_the_readers_with_tubes_form(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord]
) -> None:
    fake_extraction_repository = FakeExtractionRepository()
    service = build_service(fake_extraction_repository)

    checked_insight = asyncio.run(
        service.save_extraction(
            build_video_record(), reader, "qwen-real", insight_draft, duration_ms=95_000, job_id="run-1"
        )
    )

    saved = fake_extraction_repository.done[0]
    assert saved["model_returned"] == "qwen-real"
    assert saved["duration_ms"] == 95_000
    assert saved["job_id"] == "run-1"
    assert saved["producer"].provider == Provider.LOCAL
    assert saved["producer"].git_commit == "tube-commit"
    assert saved["producer"].fingerprint.startswith("f/agents/video_reader@abc qwen-test schema:")
    assert saved["rejected_quotes"] == checked_insight.rejected_quotes
    assert [company.name for company in checked_insight.insight.companies] == ["Synektik"]
    assert not service.is_outdated(saved["producer"])


def test_result_made_before_the_current_form_is_outdated(producer: Producer) -> None:
    assert build_service(FakeExtractionRepository()).is_outdated(producer)


def test_failure_counts_for_the_reader_and_the_form(build_video_record: Callable[..., VideoRecord]) -> None:
    fake_extraction_repository = FakeExtractionRepository()
    fake_video_repository = FakeVideoRepository()
    service = build_service(fake_extraction_repository, fake_video_repository)

    asyncio.run(service.save_failure(build_video_record(), reader, "no JSON"))
    asyncio.run(service.list_waiting(reader.fingerprint, WaitingScope.ALL))

    assert fake_extraction_repository.failed == [("video1", "no JSON")]
    assert fake_video_repository.asked_fingerprints == [fake_extraction_repository.failed_producers[0].fingerprint]


def test_new_waiting_videos_are_those_of_the_last_week_and_all_takes_those_on_hold_too() -> None:
    fake_video_repository = FakeVideoRepository()
    service = build_service(FakeExtractionRepository(), fake_video_repository)

    asyncio.run(service.list_waiting(reader.fingerprint, WaitingScope.NEW))
    asyncio.run(service.list_waiting(reader.fingerprint, WaitingScope.ALL))
    queue = asyncio.run(service.list_queue())

    new_since, everything = fake_video_repository.asked_published_after
    assert new_since is not None
    assert abs(datetime.now(UTC) - timedelta(days=7) - new_since) < timedelta(minutes=1)
    assert everything is None
    assert [(queued_video.id, queued_video.is_new) for queued_video in queue] == [
        ("fresh", True),
        ("week old", True),
        ("old", False),
    ]
    assert asyncio.run(service.count_waiting()) == WaitingCount(new=2, on_hold=1)


def test_outdated_videos_are_those_whose_result_lacks_the_current_form() -> None:
    fake_video_repository = FakeVideoRepository()
    service = build_service(FakeExtractionRepository(), fake_video_repository)

    asyncio.run(service.list_waiting(reader.fingerprint, WaitingScope.OUTDATED))

    form_tag, fingerprint = fake_video_repository.asked_outdated
    assert form_tag.startswith("schema:")
    # a failure counts for this reader with this form, as for videos never processed
    assert fingerprint == f"{reader.fingerprint} {form_tag}"
    assert fake_video_repository.asked_fingerprints == []
    assert asyncio.run(service.count_outdated()) == 2
    assert fake_video_repository.counted_outdated == form_tag


def test_a_claim_holds_the_video_for_the_reader_and_saving_frees_it(
    build_video_record: Callable[..., VideoRecord],
) -> None:
    fake_video_repository = FakeVideoRepository()
    service = build_service(FakeExtractionRepository(), fake_video_repository)

    asyncio.run(service.claim_next("job1", reader.fingerprint, WaitingScope.OUTDATED))
    job_id, lease, kind, fingerprint = fake_video_repository.claimed
    assert (job_id, kind) == ("job1", "outdated")
    assert fingerprint.startswith(f"{reader.fingerprint} schema:")
    assert lease == timedelta(minutes=30)
    asyncio.run(service.claim_next("job2", reader.fingerprint, WaitingScope.ALL))
    assert fake_video_repository.claimed[2] == "never read"

    asyncio.run(service.save_failure(build_video_record(), reader, "no JSON"))
    assert fake_video_repository.released == ["video1"]
