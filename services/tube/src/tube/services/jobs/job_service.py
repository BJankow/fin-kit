from typing import ClassVar

from tube.clients.windmill import FlowRun, WindmillClient, WindmillUnavailableError
from tube.enums import DiscoveryStep, ExtractionStatus, JobState, ReadingState
from tube.logger import Logger
from tube.repositories.extractions import Reading
from tube.repositories.videos import ClaimedVideo
from tube.services.channels import DiscoveryProgress, VideoDiscoverer
from tube.services.extractions import ExtractionService

from .schemas import Job, JobList, JobVideo

logger = Logger(__name__)


class JobService:
    """Lists the jobs: Windmill's, and a discovery of older videos running inside Tube. Stores none of them."""

    _path_start = "f/jobs/"
    _names: ClassVar[dict[str, str]] = {
        "f/jobs/process_videos": "Process",
        "f/jobs/discover_videos": "Discover",
        "f/jobs/check_companies": "Check companies",
        "f/jobs/fetch_prices": "Fetch prices",
        "f/jobs/weekly_summary": "Weekly summary",
    }
    _finished_shown = 20
    _process_path = "f/jobs/process_videos"
    _reader_path = "f/agents/video_reader"
    _step_states: ClassVar[dict[JobState, ReadingState]] = {
        JobState.RUNNING: ReadingState.READING,
        JobState.QUEUED: ReadingState.WAITING,
    }

    def __init__(
        self,
        windmill_client: WindmillClient,
        video_discoverer: VideoDiscoverer,
        extraction_service: ExtractionService,
    ) -> None:
        """Create the service.

        :param windmill_client: lists Windmill's jobs.
        :param video_discoverer: says how far a discovery inside Tube got.
        :param extraction_service: says which videos each processing run read, and which it holds now.
        """
        self._windmill_client = windmill_client
        self._video_discoverer = video_discoverer
        self._extraction_service = extraction_service

    async def list_jobs(self) -> JobList:
        """List the jobs going now and those that finished lately.

        :returns: the jobs; Windmill's are missing when it does not answer.
        """
        active_runs, finished_runs, step_states, windmill_answers = [], [], {}, True
        try:
            active_runs = await self._windmill_client.list_active(self._path_start)
            finished_runs = await self._windmill_client.list_finished(self._path_start, self._finished_shown)
            if any(flow_run.path == self._process_path for flow_run in active_runs):
                step_states = await self._windmill_client.list_step_states(self._reader_path)
        except WindmillUnavailableError as error:
            logger.warning("Could not ask Windmill for its jobs: %r", error)
            windmill_answers = False
        readings = await self._extraction_service.list_job_readings(
            [flow_run.job_id for flow_run in active_runs + finished_runs if flow_run.path == self._process_path]
        )
        claimed: dict[str, list[ClaimedVideo]] = {}
        for claimed_video in await self._extraction_service.list_claimed_videos():
            claimed.setdefault(claimed_video.claimed_by, []).append(claimed_video)
        active = [
            self._to_job(flow_run, readings.get(flow_run.job_id, []), claimed.get(flow_run.job_id, []), step_states)
            for flow_run in active_runs
        ]
        finished = [self._to_job(flow_run, readings.get(flow_run.job_id, []), [], {}) for flow_run in finished_runs]
        progress = self._video_discoverer.progress
        # the hourly discovery is Windmill's job Discover already; only a span is Tube's own
        if progress and progress.published_from:
            active.insert(0, self._to_discovery(progress))
        return JobList(active=active, finished=finished, windmill_answers=windmill_answers)

    def _to_job(
        self,
        flow_run: FlowRun,
        readings: list[Reading],
        claimed_videos: list[ClaimedVideo],
        step_states: dict[str, JobState],
    ) -> Job:
        args = flow_run.args
        detail = ""
        if args.get("video_id"):
            detail = f"one video: {args['video_id']}"
        elif "scope" in args:
            detail = f"{args['scope'] or 'all'}, up to {args.get('limit')}"
        progress = step = ""
        if flow_run.state == JobState.RUNNING and flow_run.step_number and flow_run.step_count:
            step = f"{flow_run.step_number} / {flow_run.step_count}"
        # a loop only: a step that is one script does not say how far it got
        if flow_run.state == JobState.RUNNING and flow_run.loop_total is not None:
            progress = f"{min(flow_run.loop_done + 1, flow_run.loop_total)} / {flow_run.loop_total}"
        videos = [self._to_read_video(reading) for reading in readings]
        # a run holds one video at a time; its reader step's state says whether that one is read or waits
        held_state = self._step_states.get(step_states.get(flow_run.job_id), ReadingState.CLAIMED)
        videos += [
            JobVideo(
                video_id=claimed_video.id,
                title=claimed_video.title,
                state=held_state,
                duration_ms=None,
                error_message=None,
            )
            for claimed_video in claimed_videos
        ]
        videos_left = 0
        if flow_run.state == JobState.RUNNING and flow_run.loop_total is not None:
            videos_left = max(flow_run.loop_total - len(videos), 0)
        return Job(
            name=self._names.get(flow_run.path, flow_run.path.removeprefix(self._path_start)),
            job_id=flow_run.job_id,
            state=flow_run.state,
            started_at=flow_run.started_at,
            duration_ms=flow_run.duration_ms,
            detail=detail,
            step=step,
            step_name=flow_run.step_name if step else "",
            progress=progress,
            videos=videos,
            videos_left=videos_left,
        )

    @staticmethod
    def _to_read_video(reading: Reading) -> JobVideo:
        return JobVideo(
            video_id=reading.video_id,
            title=reading.title,
            state=ReadingState.DONE if reading.status == ExtractionStatus.DONE else ReadingState.FAILED,
            duration_ms=reading.duration_ms,
            error_message=reading.error_message,
        )

    @staticmethod
    def _to_discovery(progress: DiscoveryProgress) -> Job:
        span = f"{progress.published_from:%d %b} to {progress.published_to:%d %b %Y}"
        at = f"{min(progress.done + 1, progress.total)} / {progress.total}" if progress.total else ""
        if progress.step == DiscoveryStep.PAGES:
            channel = f" (channel {progress.channel_number} of {progress.channels})" if progress.channels > 1 else ""
            step_name = f"{progress.channel_name}{channel}: " + (
                "video pages" if progress.total else "listing its videos"
            )
        elif progress.step == DiscoveryStep.CAPTIONS:
            step_name = "captions"
        else:
            step_name = str(progress.step)
        return Job(
            name="Discover older videos",
            job_id=None,
            state=JobState.RUNNING,
            started_at=progress.started_at,
            duration_ms=None,
            detail=span,
            step="",
            step_name=step_name,
            progress=at,
            videos=[],
            videos_left=0,
        )
