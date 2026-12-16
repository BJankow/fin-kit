from datetime import UTC, datetime, timedelta

from tube.clients.lm_studio import LmStudioClient, ModelServerDownError
from tube.clients.windmill import WindmillClient
from tube.enums import WaitingScope
from tube.repositories.extractions import ExtractionRepository
from tube.services.extractions import ExtractionService, WaitingCount

from .exceptions import NothingWaitingError, ProcessingRunningError
from .schemas import LocalServer, ProcessingRun, ProcessingStatus


class ProcessingService:
    """Says how the processing step stands and asks Windmill for a run. Windmill runs the readers, never Tube."""

    # the flow and its hourly schedule share the path
    _flow_path = "f/jobs/process_videos"

    # a reader's counts cover a day, so a quiet night still shows what ran in the evening
    _recent = timedelta(hours=24)

    def __init__(
        self,
        extraction_service: ExtractionService,
        extraction_repository: ExtractionRepository,
        lm_studio_client: LmStudioClient,
        windmill_client: WindmillClient,
    ) -> None:
        """Create the service.

        :param extraction_service: counts the videos waiting.
        :param extraction_repository: knows what each reader did.
        :param lm_studio_client: asks the local server what it holds.
        :param windmill_client: starts the processing flow.
        """
        self._extraction_service = extraction_service
        self._extraction_repository = extraction_repository
        self._lm_studio_client = lm_studio_client
        self._windmill_client = windmill_client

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

    async def start(self, limit: int | None) -> ProcessingRun:
        """Ask Windmill to process waiting videos now, newest first, those on hold included.

        :param limit: at most this many; None for every video waiting.
        :returns: the run.
        :raises NothingWaitingError: when no video waits.
        :raises ProcessingRunningError: when a run is going or due, the hourly one included.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        waiting = len(await self._extraction_service.list_queue())
        if not waiting:
            raise NothingWaitingError
        if await self._windmill_client.count_runs(self._flow_path):
            raise ProcessingRunningError
        # the schedule's model, so a run by hand reads as the hourly one does
        model = (await self._windmill_client.read_schedule_args(self._flow_path))["model"]
        limit = min(limit or waiting, waiting)
        job_id = await self._windmill_client.run_flow(
            self._flow_path, {"limit": limit, "scope": WaitingScope.ALL, "model": model, "video_id": ""}
        )
        return ProcessingRun(job_id=job_id, limit=limit, model=model)

    async def _ask_local_server(self) -> LocalServer:
        try:
            server_models = await self._lm_studio_client.list_models()
        except ModelServerDownError:
            return LocalServer(is_up=False, loaded_models=[])
        return LocalServer(
            is_up=True, loaded_models=[server_model for server_model in server_models if server_model.is_loaded]
        )
