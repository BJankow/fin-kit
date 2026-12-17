import asyncio
from datetime import UTC, date, datetime
from typing import cast

from tube.clients.windmill import FlowRun, WindmillClient, WindmillUnavailableError
from tube.enums import DiscoveryStep, JobState
from tube.services.channels import DiscoveryProgress, VideoDiscoverer
from tube.services.jobs import JobService

started_at = datetime(2026, 12, 17, 9, tzinfo=UTC)


def _flow_run(path: str, state: JobState, args: dict[str, object], loop_total: int | None = None) -> FlowRun:
    return FlowRun(
        job_id=f"id of {path}",
        path=path,
        state=state,
        args=args,
        started_at=started_at,
        duration_ms=None if state == JobState.RUNNING else 1000,
        loop_done=1,
        loop_total=loop_total,
    )


class FakeWindmillClient:
    def __init__(self, is_up: bool = True) -> None:
        self.is_up = is_up

    async def list_active(self, path_start: str) -> list[FlowRun]:
        if not self.is_up:
            raise WindmillUnavailableError("down")
        return [_flow_run("f/jobs/process_videos", JobState.RUNNING, {"scope": "outdated", "limit": 4}, loop_total=4)]

    async def list_finished(self, path_start: str, limit: int) -> list[FlowRun]:
        return [_flow_run("f/jobs/new_job", JobState.FAILED, {})]


class FakeVideoDiscoverer:
    def __init__(self, progress: DiscoveryProgress | None) -> None:
        self.progress = progress


span_progress = DiscoveryProgress(
    started_at=started_at,
    published_from=date(2026, 11, 25),
    published_to=date(2026, 11, 30),
    step=DiscoveryStep.PAGES,
    channel_name="One",
    channel_number=1,
    channels=2,
    done=2,
    total=9,
)


def _list(is_up: bool = True, progress: DiscoveryProgress | None = None) -> list[tuple[str, str, str]]:
    job_service = JobService(
        cast(WindmillClient, FakeWindmillClient(is_up)), cast(VideoDiscoverer, FakeVideoDiscoverer(progress))
    )
    job_list = asyncio.run(job_service.list_jobs())
    return [(job.name, job.detail, job.progress) for job in job_list.active + job_list.finished]


def test_windmills_jobs_are_named_and_say_how_far_they_got() -> None:
    assert _list() == [
        ("Process", "outdated, up to 4", "video 2 of 4"),
        # a job Tube has no name for shows its path
        ("new_job", "", ""),
    ]


def test_a_span_discovery_inside_tube_comes_first_and_shows_even_when_windmill_does_not_answer() -> None:
    assert _list(is_up=False, progress=span_progress) == [
        ("Discover older videos", "25 Nov to 30 Nov 2026", "One (channel 1 of 2): page 3 of 9")
    ]
