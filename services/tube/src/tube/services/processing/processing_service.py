from datetime import UTC, datetime, timedelta

from tube.clients.lm_studio import LmStudioClient, ModelServerDownError
from tube.clients.windmill import WindmillClient, WindmillUnavailableError
from tube.enums import WaitingScope
from tube.logger import Logger
from tube.repositories.extractions import ExtractionRepository
from tube.services.extractions import ExtractionService, WaitingCount
from tube.services.videos import VideoService

from .exceptions import NothingWaitingError, ProcessingRunningError
from .schemas import CurrentRun, LocalServer, ProcessingRun, ProcessingStatus

logger = Logger(__name__)


class ProcessingService:
    """Says how the processing step stands and asks Windmill for a run. Windmill runs the readers, never Tube."""

    # the flow and its hourly schedule share the path
    _flow_path = "f/jobs/process_videos"

    # a reader's counts cover a day, so a quiet night still shows what ran in the evening
    _recent = timedelta(hours=24)

    def __init__(
        self,
        extraction_service: ExtractionService,
        video_service: VideoService,
        extraction_repository: ExtractionRepository,
        lm_studio_client: LmStudioClient,
        windmill_client: WindmillClient,
    ) -> None:
        """Create the service.

        :param extraction_service: counts the videos waiting.
        :param video_service: finds the one video to process again.
        :param extraction_repository: knows what each reader did.
        :param lm_studio_client: asks the local server what it holds.
        :param windmill_client: starts the processing flow.
        """
        self._extraction_service = extraction_service
        self._video_service = video_service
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
            outdated=await self._extraction_service.count_outdated(),
            current_run=await self.find_current_run(),
            queue=queue,
            readers=await self._extraction_repository.list_reader_activity(datetime.now(UTC) - self._recent),
            local_server=await self._ask_local_server(),
        )

    async def find_current_run(self) -> CurrentRun | None:
        """Ask Windmill for the processing run going or due now, the hourly one included.

        :returns: the run and how far it got; None when there is none or Windmill does not answer.
        """
        try:
            flow_run = await self._windmill_client.find_run(self._flow_path)
        except WindmillUnavailableError as error:
            logger.warning("Could not ask Windmill for the processing run: %r", error)
            return None
        if flow_run is None:
            return None
        video_id = flow_run.args.get("video_id") or None
        return CurrentRun(
            job_id=flow_run.job_id,
            started_at=flow_run.started_at,
            video_id=video_id,
            # a run started without a scope takes all, as the flow does
            scope=None if video_id else WaitingScope(flow_run.args.get("scope") or WaitingScope.ALL),
            done=flow_run.loop_done,
            total=flow_run.loop_total,
        )

    async def start(self, limit: int | None, waiting_scope: WaitingScope = WaitingScope.ALL) -> ProcessingRun:
        """Ask Windmill to process waiting videos now, newest first.

        :param limit: at most this many; None for every video waiting.
        :param waiting_scope: the new ones, those on hold too, or those whose result is outdated.
        :returns: the run.
        :raises NothingWaitingError: when no video waits.
        :raises ProcessingRunningError: when a run is going or due, the hourly one included.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        waiting = await self._count_waiting(waiting_scope)
        if not waiting:
            raise NothingWaitingError
        limit = min(limit or waiting, waiting)
        return await self._run(limit=limit, waiting_scope=waiting_scope, video_id="")

    async def start_video(self, video_id: str) -> ProcessingRun:
        """Ask Windmill to process one video now, also one processed before. Its new result is shown from then on.

        :param video_id: YouTube video ID.
        :returns: the run.
        :raises VideoNotFoundError: when the video is not stored.
        :raises TranscriptMissingError: when it has no transcript yet.
        :raises ProcessingRunningError: when a run is going or due, the hourly one included.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        await self._video_service.get_transcript(video_id)
        return await self._run(limit=1, waiting_scope=WaitingScope.ALL, video_id=video_id)

    async def _count_waiting(self, waiting_scope: WaitingScope) -> int:
        if waiting_scope == WaitingScope.OUTDATED:
            return await self._extraction_service.count_outdated()
        queue = await self._extraction_service.list_queue()
        return len([queued_video for queued_video in queue if waiting_scope == WaitingScope.ALL or queued_video.is_new])

    async def _run(self, limit: int, waiting_scope: WaitingScope, video_id: str) -> ProcessingRun:
        if await self._windmill_client.count_runs(self._flow_path):
            raise ProcessingRunningError
        # the schedule's model, so a run by hand reads as the hourly one does
        model = (await self._windmill_client.read_schedule_args(self._flow_path))["model"]
        job_id = await self._windmill_client.run_flow(
            self._flow_path, {"limit": limit, "scope": waiting_scope, "model": model, "video_id": video_id}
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
