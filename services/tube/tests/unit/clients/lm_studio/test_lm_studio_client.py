import asyncio
from collections.abc import Callable

import httpx
import pytest

from tube.clients.lm_studio import LmStudioClient, ModelServerDownError, ServerModel, Settings

models = {
    "data": [
        {"id": "qwen/qwen3.8-27b", "state": "loaded", "loaded_context_length": 32768},
        {"id": "nomic-embed", "state": "not-loaded"},
    ]
}


def list_models(respond: httpx.MockTransport) -> list[ServerModel]:
    async def run() -> list[ServerModel]:
        async with httpx.AsyncClient(transport=respond) as http_client:
            return await LmStudioClient(http_client, Settings(url="http://server:1234/")).list_models()

    return asyncio.run(run())


def test_models_say_which_are_loaded_and_with_what_context() -> None:
    requested: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200, json=models)

    assert list_models(httpx.MockTransport(respond)) == [
        ServerModel(id="qwen/qwen3.8-27b", is_loaded=True, context_length=32768),
        ServerModel(id="nomic-embed", is_loaded=False, context_length=None),
    ]
    assert requested == ["http://server:1234/api/v0/models"]


def refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


@pytest.mark.parametrize("respond", [refuse, lambda _: httpx.Response(500)])
def test_a_server_that_does_not_answer_is_down(respond: Callable[[httpx.Request], httpx.Response]) -> None:
    with pytest.raises(ModelServerDownError):
        list_models(httpx.MockTransport(respond))
