import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from tube.clients.windmill import Settings, WindmillClient, WindmillUnavailableError


def call[T](respond: Callable[[httpx.Request], httpx.Response], use: Callable[[WindmillClient], Awaitable[T]]) -> T:
    async def run() -> T:
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http_client:
            settings = Settings(url="http://windmill:8000/", workspace="fin-kit", token=SecretStr("secret"))
            return await use(WindmillClient(http_client, settings))

    return asyncio.run(run())


def test_runs_are_counted_by_flow_path_leaving_out_those_queued_for_later() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=[{"id": "a"}])

    assert call(respond, lambda windmill_client: windmill_client.count_runs("f/jobs/process_videos")) == 1
    assert requests[0].url.path == "/api/w/fin-kit/jobs/queue/list"
    assert requests[0].url.params["script_path_exact"] == "f/jobs/process_videos"
    assert requests[0].url.params["scheduled_for_before_now"] == "true"
    assert requests[0].headers["Authorization"] == "Bearer secret"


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


@pytest.mark.parametrize(
    "respond",
    [
        lambda request: httpx.Response(403, text="Required scope: jobs:run:flows"),
        lambda request: (_ for _ in ()).throw(httpx.ConnectError("refused", request=request)),
    ],
)
def test_a_refusal_or_silence_is_unavailable(respond: Callable[[httpx.Request], httpx.Response]) -> None:
    with pytest.raises(WindmillUnavailableError):
        call(respond, lambda windmill_client: windmill_client.count_runs("f/jobs/process_videos"))
