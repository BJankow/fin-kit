from typing import ClassVar

from tube.clients.windmill import FlowRun, WindmillClient, WindmillUnavailableError
from tube.enums import DiscoveryStep, JobState
from tube.logger import Logger
from tube.services.channels import DiscoveryProgress, VideoDiscoverer

from .schemas import Job, JobList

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

    def __init__(self, windmill_client: WindmillClient, video_discoverer: VideoDiscoverer) -> None:
        """Create the service.

        :param windmill_client: lists Windmill's jobs.
        :param video_discoverer: says how far a discovery inside Tube got.
        """
        self._windmill_client = windmill_client
        self._video_discoverer = video_discoverer

    async def list_jobs(self) -> JobList:
        """List the jobs going now and those that finished lately.

        :returns: the jobs; Windmill's are missing when it does not answer.
        """
        active, finished, windmill_answers = [], [], True
        try:
            active = [self._to_job(flow_run) for flow_run in await self._windmill_client.list_active(self._path_start)]
            finished = [
                self._to_job(flow_run)
                for flow_run in await self._windmill_client.list_finished(self._path_start, self._finished_shown)
            ]
        except WindmillUnavailableError as error:
            logger.warning("Could not ask Windmill for its jobs: %r", error)
            windmill_answers = False
        progress = self._video_discoverer.progress
        # the hourly discovery is Windmill's job Discover already; only a span is Tube's own
        if progress and progress.published_from:
            active.insert(0, self._to_discovery(progress))
        return JobList(active=active, finished=finished, windmill_answers=windmill_answers)

    def _to_job(self, flow_run: FlowRun) -> Job:
        args = flow_run.args
        detail = ""
        if args.get("video_id"):
            detail = f"one video: {args['video_id']}"
        elif "scope" in args:
            detail = f"{args['scope'] or 'all'}, up to {args.get('limit')}"
        progress = ""
        if flow_run.state == JobState.RUNNING and flow_run.loop_total is not None:
            item = "video" if flow_run.path == "f/jobs/process_videos" else "item"
            progress = f"{item} {min(flow_run.loop_done + 1, flow_run.loop_total)} of {flow_run.loop_total}"
        return Job(
            name=self._names.get(flow_run.path, flow_run.path.removeprefix(self._path_start)),
            job_id=flow_run.job_id,
            state=flow_run.state,
            started_at=flow_run.started_at,
            duration_ms=flow_run.duration_ms,
            detail=detail,
            progress=progress,
        )

    @staticmethod
    def _to_discovery(progress: DiscoveryProgress) -> Job:
        span = f"{progress.published_from:%d %b} to {progress.published_to:%d %b %Y}"
        at = f"{min(progress.done + 1, progress.total)} of {progress.total}" if progress.total else ""
        if progress.step == DiscoveryStep.PAGES:
            channel = f" (channel {progress.channel_number} of {progress.channels})" if progress.channels > 1 else ""
            step = f"{progress.channel_name}{channel}: " + (f"page {at}" if progress.total else "listing its videos")
        elif progress.step == DiscoveryStep.CAPTIONS:
            step = f"captions {at}".strip()
        else:
            step = str(progress.step)
        return Job(
            name="Discover older videos",
            job_id=None,
            state=JobState.RUNNING,
            started_at=progress.started_at,
            duration_ms=None,
            detail=span,
            progress=step,
        )
