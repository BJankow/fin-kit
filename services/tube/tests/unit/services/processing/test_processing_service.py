import asyncio
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from tube.clients.lm_studio import LmStudioClient, ModelServerDownError, ServerModel
from tube.clients.windmill import FlowRun, WindmillClient, WindmillUnavailableError
from tube.enums import JobState, WaitingScope
from tube.repositories.extractions import ExtractionRepository, ReaderActivity
from tube.services.extractions import ExtractionService, QueuedVideo
from tube.services.processing import (
    CurrentRun,
    LocalServer,
    NothingWaitingError,
    ProcessingRun,
    ProcessingService,
    VideoClaimedError,
)
from tube.services.videos import VideoNotFoundError, VideoService, VideoTranscript

qwen = ServerModel(id="qwen", is_loaded=True, context_length=32768)


class FakeExtractionService:
    def __init__(self, waiting: int = 0, outdated: int = 0, claimed: int = 0) -> None:
        self.outdated = outdated
        self.queue = [
            QueuedVideo(
                id=f"v{index}",
                title="t",
                creator_id="UC1",
                creator_name="c",
                published_at=datetime(2026, 12, 1, tzinfo=UTC),
                is_claimed=index < claimed,
                is_new=False,
            )
            for index in range(waiting)
        ]

    async def list_queue(self) -> list[QueuedVideo]:
        return self.queue

    async def count_outdated(self) -> int:
        return self.outdated


class FakeVideoService:
    async def list_claimed(self) -> dict[str, str]:
        return {"v8": "job0"}

    async def get_transcript(self, video_id: str) -> VideoTranscript:
        if video_id not in {"v8", "v9"}:
            raise VideoNotFoundError
        return VideoTranscript(
            id="v9", title="t", creator_name="c", published_on=datetime(2026, 12, 1).date(), transcript="text"
        )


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
    def __init__(self, flow_runs: list[FlowRun] | None = None, is_up: bool = True) -> None:
        self.flow_runs = flow_runs or []
        self.is_up = is_up
        self.started: list[tuple[str, dict[str, Any]]] = []

    async def list_active(self, path_start: str) -> list[FlowRun]:
        if not self.is_up:
            raise WindmillUnavailableError("down")
        return self.flow_runs

    async def read_schedule_args(self, schedule_path: str) -> dict[str, Any]:
        return {"limit": 20, "scope": "new", "model": "qwen", "video_id": ""}

    async def run_flow(self, flow_path: str, args: dict[str, Any]) -> str:
        self.started.append((flow_path, args))
        return "job1"


def _build(
    is_up: bool = True,
    waiting: int = 0,
    windmill_client: FakeWindmillClient | None = None,
    outdated: int = 0,
    claimed: int = 0,
) -> ProcessingService:
    return ProcessingService(
        cast(ExtractionService, FakeExtractionService(waiting, outdated, claimed)),
        cast(VideoService, FakeVideoService()),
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


def test_a_second_run_starts_beside_one_going_and_counts_only_free_videos() -> None:
    windmill_client = FakeWindmillClient()
    processing_run = asyncio.run(_build(waiting=3, claimed=1, windmill_client=windmill_client).start(None))
    assert processing_run.limit == 2


def test_no_run_when_nothing_waits() -> None:
    with pytest.raises(NothingWaitingError):
        asyncio.run(_build(waiting=0).start(None))


def test_a_run_of_outdated_videos_takes_as_many_as_are_outdated() -> None:
    windmill_client = FakeWindmillClient()
    processing_run = asyncio.run(
        _build(waiting=3, outdated=2, windmill_client=windmill_client).start(None, WaitingScope.OUTDATED)
    )
    assert processing_run.limit == 2
    assert windmill_client.started[0][1]["scope"] == "outdated"


def test_no_run_of_outdated_videos_when_none_is_outdated() -> None:
    with pytest.raises(NothingWaitingError):
        asyncio.run(_build(waiting=3).start(None, WaitingScope.OUTDATED))


def test_one_video_is_processed_again_by_its_id() -> None:
    windmill_client = FakeWindmillClient()
    asyncio.run(_build(windmill_client=windmill_client).start_video("v9"))
    assert windmill_client.started == [
        ("f/jobs/process_videos", {"limit": 1, "scope": "all", "model": "qwen", "video_id": "v9"})
    ]


def test_an_unknown_video_is_not_sent_to_windmill() -> None:
    windmill_client = FakeWindmillClient()
    with pytest.raises(VideoNotFoundError):
        asyncio.run(_build(windmill_client=windmill_client).start_video("v0"))
    with pytest.raises(VideoClaimedError):
        asyncio.run(_build(windmill_client=windmill_client).start_video("v8"))
    assert windmill_client.started == []


started_at = datetime(2026, 12, 17, 9, tzinfo=UTC)


@pytest.mark.parametrize(
    ("args", "expected_video_id", "expected_scope"),
    [
        ({"video_id": "v9", "scope": "all", "limit": 1}, "v9", None),
        ({"video_id": "", "scope": "outdated", "limit": 2}, None, WaitingScope.OUTDATED),
        # the hourly run's inputs come from its schedule; a run without a scope takes all
        ({}, None, WaitingScope.ALL),
    ],
)
def test_the_current_run_says_what_it_processes_and_how_far_it_got(
    args: dict[str, Any], expected_video_id: str | None, expected_scope: WaitingScope | None
) -> None:
    flow_run = FlowRun(
        job_id="job1",
        path="f/jobs/process_videos",
        state=JobState.RUNNING,
        args=args,
        started_at=started_at,
        duration_ms=None,
        loop_done=1,
        loop_total=2,
        step_number=3,
        step_count=3,
        step_name="One video at a time",
    )
    status = asyncio.run(_build(outdated=4, windmill_client=FakeWindmillClient(flow_runs=[flow_run])).get_status())
    assert status.outdated == 4
    assert status.current_runs == [
        CurrentRun(
            job_id="job1", started_at=started_at, video_id=expected_video_id, scope=expected_scope, done=1, total=2
        )
    ]


def test_windmill_not_answering_shows_no_run_rather_than_an_error() -> None:
    status = asyncio.run(_build(windmill_client=FakeWindmillClient(is_up=False)).get_status())
    assert status.current_runs == []
