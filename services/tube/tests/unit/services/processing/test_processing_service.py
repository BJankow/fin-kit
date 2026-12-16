import asyncio
from datetime import datetime
from typing import cast

from tube.clients.lm_studio import LmStudioClient, ModelServerDownError, ServerModel
from tube.repositories.extractions import ExtractionRepository, ReaderActivity
from tube.services.extractions import ExtractionService, WaitingCount
from tube.services.processing import LocalServer, ProcessingService

qwen = ServerModel(id="qwen", is_loaded=True, context_length=32768)


class FakeExtractionService:
    async def count_waiting(self) -> WaitingCount:
        return WaitingCount(new=1, on_hold=2)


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


def _get_local_server(is_up: bool) -> LocalServer:
    processing_service = ProcessingService(
        cast(ExtractionService, FakeExtractionService()),
        cast(ExtractionRepository, FakeExtractionRepository()),
        cast(LmStudioClient, FakeLmStudioClient(is_up)),
    )
    return asyncio.run(processing_service.get_status()).local_server


def test_an_answering_server_lists_only_its_loaded_models() -> None:
    assert _get_local_server(is_up=True) == LocalServer(is_up=True, loaded_models=[qwen])


def test_a_server_that_does_not_answer_is_down_not_an_error() -> None:
    assert _get_local_server(is_up=False) == LocalServer(is_up=False, loaded_models=[])
