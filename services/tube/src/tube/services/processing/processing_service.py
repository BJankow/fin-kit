from datetime import UTC, datetime, timedelta

from tube.clients.lm_studio import LmStudioClient, ModelServerDownError
from tube.repositories.extractions import ExtractionRepository
from tube.services.extractions import ExtractionService, WaitingCount

from .schemas import LocalServer, ProcessingStatus


class ProcessingService:
    """Says how the processing step stands. It starts nothing: Windmill runs the readers."""

    # a reader's counts cover a day, so a quiet night still shows what ran in the evening
    _recent = timedelta(hours=24)

    def __init__(
        self,
        extraction_service: ExtractionService,
        extraction_repository: ExtractionRepository,
        lm_studio_client: LmStudioClient,
    ) -> None:
        """Create the service.

        :param extraction_service: counts the videos waiting.
        :param extraction_repository: knows what each reader did.
        :param lm_studio_client: asks the local server what it holds.
        """
        self._extraction_service = extraction_service
        self._extraction_repository = extraction_repository
        self._lm_studio_client = lm_studio_client

    async def get_status(self) -> ProcessingStatus:
        """Gather what waits, what each reader did lately and whether the local server answers.

        :returns: the status.
        """
        queue = await self._extraction_service.list_queue()
        return ProcessingStatus(
            waiting=WaitingCount.of(queue),
            queue=queue,
            readers=await self._extraction_repository.list_reader_activity(datetime.now(UTC) - self._recent),
            local_server=await self._ask_local_server(),
        )

    async def _ask_local_server(self) -> LocalServer:
        try:
            server_models = await self._lm_studio_client.list_models()
        except ModelServerDownError:
            return LocalServer(is_up=False, loaded_models=[])
        return LocalServer(
            is_up=True, loaded_models=[server_model for server_model in server_models if server_model.is_loaded]
        )
