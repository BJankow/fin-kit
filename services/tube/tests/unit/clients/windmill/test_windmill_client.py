import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from tube.clients.windmill import Settings, WindmillClient, WindmillUnavailableError
from tube.enums import JobState


def call[T](respond: Callable[[httpx.Request], httpx.Response], use: Callable[[WindmillClient], Awaitable[T]]) -> T:
    async def run() -> T:
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http_client:
            settings = Settings(url="http://windmill:8000/", workspace="fin-kit", token=SecretStr("secret"))
            return await use(WindmillClient(http_client, settings))

    return asyncio.run(run())


def test_a_schedule_gives_its_args() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/w/fin-kit/schedules/get/f/jobs/process_videos"
        return httpx.Response(200, json={"args": {"model": "qwen"}, "enabled": True})

    args = call(respond, lambda windmill_client: windmill_client.read_schedule_args("f/jobs/process_videos"))
    assert args == {"model": "qwen"}


def test_a_started_flow_gives_its_bare_job_id() -> None:
    sent: list[Any] = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/w/fin-kit/jobs/run/f/f/jobs/process_videos"
        sent.append(request.content)
        return httpx.Response(201, text="01a27cdf-a4ec", headers={"content-type": "text/plain"})

    job_id = call(respond, lambda windmill_client: windmill_client.run_flow("f/jobs/process_videos", {"limit": 2}))
    assert job_id == "01a27cdf-a4ec"
    assert sent == [b'{"limit":2}']


def test_no_run_going_is_an_empty_list() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.params["script_path_start"] == "f/jobs/"
        assert request.url.params["scheduled_for_before_now"] == "true"
        assert request.headers["Authorization"] == "Bearer secret"
        return httpx.Response(200, json=[])

    assert call(respond, lambda windmill_client: windmill_client.list_active("f/jobs/")) == []


@pytest.mark.parametrize(
    ("modules", "expected_done", "expected_total"),
    [
        # still listing the videos: the loop has not started
        ([{"id": "videos", "type": "InProgress"}, {"id": "each", "type": "WaitingForPriorSteps"}], 0, None),
        # in the loop, on its second item of three
        ([{"id": "each", "type": "InProgress", "iterator": {"index": 1, "itered_len": 3}}], 1, 3),
        # the loop done, the flow closing
        ([{"id": "each", "type": "Success", "flow_jobs": ["x", "y"]}], 2, 2),
    ],
)
def test_a_run_going_says_how_far_its_loop_got(
    modules: list[dict[str, Any]], expected_done: int, expected_total: int | None
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/w/fin-kit/jobs/queue/list":
            return httpx.Response(200, json=[{"id": "job1"}])
        assert request.url.path == "/api/w/fin-kit/jobs_u/get/job1"
        job = {
            "id": "job1",
            "script_path": "f/jobs/process_videos",
            "args": {"limit": 3},
            "started_at": "2026-12-17T09:00:00Z",
            "flow_status": {"step": len(modules) - 1, "modules": modules},
            "raw_flow": {"modules": [{"id": module["id"], "summary": f"Step {module['id']}"} for module in modules]},
        }
        return httpx.Response(200, json=job)

    (flow_run,) = call(respond, lambda windmill_client: windmill_client.list_active("f/jobs/"))
    assert (flow_run.path, flow_run.state, flow_run.args) == ("f/jobs/process_videos", JobState.RUNNING, {"limit": 3})
    assert (flow_run.loop_done, flow_run.loop_total) == (expected_done, expected_total)
    # on its last step, named as the flow's file names it
    assert (flow_run.step_number, flow_run.step_count) == (len(modules), len(modules))
    assert flow_run.step_name == f"Step {modules[-1]['id']}"


def test_a_step_in_the_queue_says_by_its_run_whether_it_runs_or_waits() -> None:
    queue = [{"id": "reading", "running": True}, {"id": "waiting", "running": False}]
    jobs = {"reading": {"root_job": "run-1"}, "waiting": {"root_job": "run-2"}}

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/jobs/queue/list"):
            assert request.url.params["script_path_exact"] == "f/agents/video_reader"
            return httpx.Response(200, json=queue)
        return httpx.Response(200, json=jobs[request.url.path.rsplit("/", 1)[-1]])

    states = call(respond, lambda windmill_client: windmill_client.list_step_states("f/agents/video_reader"))
    assert states == {"run-1": JobState.RUNNING, "run-2": JobState.QUEUED}


def test_finished_runs_say_how_they_ended_leaving_out_windmills_own_work() -> None:
    jobs = [
        {"id": "a", "script_path": "f/jobs/process_videos", "job_kind": "flow", "success": True, "duration_ms": 9},
        {"id": "b", "script_path": "f/jobs/check_companies", "job_kind": "flow", "success": False},
        {"id": "c", "script_path": "f/jobs/fetch_prices", "job_kind": "script", "success": False, "canceled": True},
        {"id": "d", "script_path": "f/jobs/process_videos", "job_kind": "flowdependencies", "success": True},
    ]

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/w/fin-kit/jobs/completed/list"
        assert request.url.params["is_skipped"] == "false"
        return httpx.Response(200, json=jobs)

    flow_runs = call(respond, lambda windmill_client: windmill_client.list_finished("f/jobs/", 20))
    assert [(flow_run.job_id, flow_run.state) for flow_run in flow_runs] == [
        ("a", JobState.DONE),
        ("b", JobState.FAILED),
        ("c", JobState.CANCELED),
    ]


@pytest.mark.parametrize(
    "respond",
    [
        lambda request: httpx.Response(403, text="Required scope: jobs:run:flows"),
        lambda request: (_ for _ in ()).throw(httpx.ConnectError("refused", request=request)),
    ],
)
def test_a_refusal_or_silence_is_unavailable(respond: Callable[[httpx.Request], httpx.Response]) -> None:
    with pytest.raises(WindmillUnavailableError):
        call(respond, lambda windmill_client: windmill_client.list_active("f/jobs/"))
