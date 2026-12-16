import asyncio
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from tube.clients.lm_studio import LmStudioClient, ModelServerDownError, ServerModel
from tube.clients.windmill import WindmillClient
from tube.repositories.extractions import ExtractionRepository, ReaderActivity
from tube.services.extractions import ExtractionService, QueuedVideo
from tube.services.processing import (
    LocalServer,
    NothingWaitingError,
    ProcessingRun,
    ProcessingRunningError,
    ProcessingService,
)

qwen = ServerModel(id="qwen", is_loaded=True, context_length=32768)


class FakeExtractionService:
    def __init__(self, waiting: int = 0) -> None:
        self.queue = [
            QueuedVideo(
                id=f"v{index}",
                title="t",
                creator_id="UC1",
                creator_name="c",
                published_at=datetime(2026, 12, 1, tzinfo=UTC),
                is_new=False,
            )
            for index in range(waiting)
        ]

    async def list_queue(self) -> list[QueuedVideo]:
        return self.queue


class FakeExtractionRepository:
    async def list_reader_activity(self, since: datetime) -> list[ReaderActivity]:
        self.since = since
        return []


class FakeLmStudioClient:
    def __init__(self, is_up: bool) -> None:
        self.is_up = is_up

    async def list_models(self) -> list[ServerModel]:
        if not self.is_up:
            raise ModelServerDownError
        return [qwen, ServerModel(id="embed", is_loaded=False, context_length=None)]


class FakeWindmillClient:
    def __init__(self, runs: int = 0) -> None:
        self.runs = runs
        self.started: list[tuple[str, dict[str, Any]]] = []

    async def count_runs(self, flow_path: str) -> int:
        return self.runs

    async def read_schedule_args(self, schedule_path: str) -> dict[str, Any]:
        return {"limit": 20, "scope": "new", "model": "qwen", "video_id": ""}

    async def run_flow(self, flow_path: str, args: dict[str, Any]) -> str:
        self.started.append((flow_path, args))
        return "job1"


def _build(
    is_up: bool = True, waiting: int = 0, windmill_client: FakeWindmillClient | None = None
) -> ProcessingService:
    return ProcessingService(
        cast(ExtractionService, FakeExtractionService(waiting)),
        cast(ExtractionRepository, FakeExtractionRepository()),
        cast(LmStudioClient, FakeLmStudioClient(is_up)),
        cast(WindmillClient, windmill_client or FakeWindmillClient()),
    )


def _get_local_server(is_up: bool) -> LocalServer:
    processing_service = _build(is_up)
    return asyncio.run(processing_service.get_status()).local_server


def test_an_answering_server_lists_only_its_loaded_models() -> None:
    assert _get_local_server(is_up=True) == LocalServer(is_up=True, loaded_models=[qwen])


def test_a_server_that_does_not_answer_is_down_not_an_error() -> None:
    assert _get_local_server(is_up=False) == LocalServer(is_up=False, loaded_models=[])


@pytest.mark.parametrize(("limit", "expected"), [(2, 2), (None, 3), (50, 3)])
def test_a_run_takes_the_waiting_on_hold_too_with_the_schedules_model(limit: int | None, expected: int) -> None:
    windmill_client = FakeWindmillClient()
    processing_run = asyncio.run(_build(waiting=3, windmill_client=windmill_client).start(limit))
    assert processing_run == ProcessingRun(job_id="job1", limit=expected, model="qwen")
    assert windmill_client.started == [
        ("f/jobs/process_videos", {"limit": expected, "scope": "all", "model": "qwen", "video_id": ""})
    ]


def test_no_second_run_while_one_goes() -> None:
    windmill_client = FakeWindmillClient(runs=1)
    with pytest.raises(ProcessingRunningError):
        asyncio.run(_build(waiting=3, windmill_client=windmill_client).start(None))
    assert windmill_client.started == []


def test_no_run_when_nothing_waits() -> None:
    with pytest.raises(NothingWaitingError):
        asyncio.run(_build(waiting=0).start(None))
