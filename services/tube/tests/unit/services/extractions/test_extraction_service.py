import asyncio
from collections.abc import Callable
from typing import Any, cast

import pytest

from tube.clients.llm import ExtractionFailedError, LlmReply, LlmUnavailableError, VideoText
from tube.enums import Provider
from tube.repositories.extractions import ExtractionRepository, Producer
from tube.repositories.videos import VideoRecord, VideoRepository
from tube.schemas import InsightDraft
from tube.services.extractions import ExtractionService, InsightChecker, Reader


class FakeLlmClient:
    def __init__(self, answers: list[InsightDraft | Exception]) -> None:
        self.answers = answers
        self.read: list[VideoText] = []

    async def read_video(self, video_text: VideoText) -> LlmReply:
        self.read.append(video_text)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return LlmReply(insight_draft=answer, model_returned="claude-real")

    async def close(self) -> None:
        pass


class FakeVideoRepository:
    def __init__(self, video_records: list[VideoRecord]) -> None:
        self.video_records = video_records
        self.unfollowed: set[str] = set()

    async def list_never_read(self, fingerprint: str, max_failures: int) -> list[VideoRecord]:
        return self.video_records

    async def is_followed(self, video_id: str) -> bool:
        return video_id not in self.unfollowed


class FakeExtractionRepository:
    def __init__(self) -> None:
        self.done: list[dict[str, Any]] = []
        self.failed: list[tuple[str, str]] = []
        self.failed_producers: list[Producer] = []

    async def save_done(self, **values: Any) -> None:  # noqa: ANN401
        self.done.append(values)

    async def save_failed(self, video_id: str, producer: Producer, error: str) -> None:
        self.failed.append((video_id, error))
        self.failed_producers.append(producer)


def build_service(
    fake_llm_client: FakeLlmClient,
    video_records: list[VideoRecord],
    fake_extraction_repository: FakeExtractionRepository,
    producer: Producer,
    unfollowed: set[str] | None = None,
) -> ExtractionService:
    fake_video_repository = FakeVideoRepository(video_records)
    fake_video_repository.unfollowed = unfollowed or set()
    return ExtractionService(
        fake_llm_client,
        InsightChecker(),
        cast(VideoRepository, fake_video_repository),
        cast(ExtractionRepository, fake_extraction_repository),
        producer,
    )


def test_result_is_saved_with_the_version_that_made_it(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord], producer: Producer
) -> None:
    fake_llm_client = FakeLlmClient([insight_draft])
    fake_extraction_repository = FakeExtractionRepository()

    asyncio.run(build_service(fake_llm_client, [build_video_record()], fake_extraction_repository, producer).read_new())

    saved = fake_extraction_repository.done[0]
    assert saved["producer"] == producer
    assert saved["model_returned"] == "claude-real"
    assert len(saved["rejected_quotes"]) == 5
    assert "Synektiku odległym" in fake_llm_client.read[0].transcript


def test_one_failed_video_does_not_stop_the_next(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord], producer: Producer
) -> None:
    fake_extraction_repository = FakeExtractionRepository()
    video_records = [build_video_record("bad"), build_video_record("good")]
    fake_llm_client = FakeLlmClient([ExtractionFailedError("refusal"), insight_draft])

    asyncio.run(build_service(fake_llm_client, video_records, fake_extraction_repository, producer).read_new())

    assert fake_extraction_repository.failed == [("bad", "refusal")]
    assert [saved["video_id"] for saved in fake_extraction_repository.done] == ["good"]


def test_unavailable_llm_is_not_the_videos_fault(
    build_video_record: Callable[..., VideoRecord], producer: Producer
) -> None:
    fake_extraction_repository = FakeExtractionRepository()
    fake_llm_client = FakeLlmClient([LlmUnavailableError("wrong key")])
    service = build_service(
        fake_llm_client, [build_video_record(), build_video_record("video2")], fake_extraction_repository, producer
    )

    with pytest.raises(LlmUnavailableError):
        asyncio.run(service.read_new())

    assert len(fake_llm_client.read) == 1
    assert fake_extraction_repository.failed == []


def test_channel_removed_during_the_reading_is_not_paid_for(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord], producer: Producer
) -> None:
    fake_llm_client = FakeLlmClient([insight_draft])
    fake_extraction_repository = FakeExtractionRepository()
    video_records = [build_video_record("removed"), build_video_record("followed")]

    asyncio.run(
        build_service(fake_llm_client, video_records, fake_extraction_repository, producer, {"removed"}).read_new()
    )

    assert [saved["video_id"] for saved in fake_extraction_repository.done] == ["followed"]


reader = Reader(provider=Provider.LOCAL, model_requested="qwen-test", fingerprint="agent-hash")


def test_reading_from_outside_is_checked_and_saved_as_the_readers(
    insight_draft: InsightDraft, build_video_record: Callable[..., VideoRecord], producer: Producer
) -> None:
    fake_extraction_repository = FakeExtractionRepository()
    service = build_service(FakeLlmClient([]), [], fake_extraction_repository, producer)

    checked_insight = asyncio.run(service.save_reading(build_video_record(), reader, "qwen-real", insight_draft))

    saved = fake_extraction_repository.done[0]
    assert saved["model_returned"] == "qwen-real"
    assert saved["producer"].provider == Provider.LOCAL
    assert saved["producer"].fingerprint == "agent-hash"
    assert saved["producer"].git_commit == producer.git_commit
    assert saved["rejected_quotes"] == checked_insight.rejected_quotes
    assert [company.name for company in checked_insight.insight.companies] == ["Synektik"]


def test_failure_from_outside_counts_for_the_reader(
    build_video_record: Callable[..., VideoRecord], producer: Producer
) -> None:
    fake_extraction_repository = FakeExtractionRepository()
    service = build_service(FakeLlmClient([]), [], fake_extraction_repository, producer)

    asyncio.run(service.save_failure(build_video_record(), reader, "no JSON"))

    assert fake_extraction_repository.failed == [("video1", "no JSON")]
    assert fake_extraction_repository.failed_producers[0].fingerprint == "agent-hash"
