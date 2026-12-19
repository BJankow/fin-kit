from typing import Any

import httpx

from tube.enums import JobState

from .exceptions import WindmillUnavailableError
from .schemas import FlowRun
from .settings import Settings


class WindmillClient:
    """Starts a Windmill flow and reads its runs and schedule. The flow runs the models, never Tube."""

    # a page waits for this; starting a flow only queues it
    _timeout = 5

    def __init__(self, http_client: httpx.AsyncClient, settings: Settings) -> None:
        """Create the client.

        :param http_client: client for the requests.
        :param settings: where Windmill is and the token.
        """
        self._http_client = http_client
        self._api = f"{settings.url.rstrip('/')}/api/w/{settings.workspace}"
        self._headers = {"Authorization": f"Bearer {settings.token.get_secret_value()}"}

    async def list_active(self, path_start: str) -> list[FlowRun]:
        """List the runs going or due now, with their inputs and how far their loops got.

        :param path_start: the start of the paths to list, such as f/jobs/ for every job.
        :returns: the runs, newest first; one a schedule queued for later is left out.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        params = {"script_path_start": path_start, "is_flow_step": "false", "scheduled_for_before_now": "true"}
        flow_runs = []
        for queued_job in await self._call("GET", "/jobs/queue/list", params=params):
            # the list leaves out inputs and the flow's progress: the job itself has them
            job = await self._call("GET", f"/jobs_u/get/{queued_job['id']}")
            loop_done, loop_total = 0, None
            flow_status = job.get("flow_status") or {}
            modules = flow_status.get("modules", [])
            # the flow's own steps, with the summaries its file gives them; a loop's inner steps are not counted
            names = [
                module.get("summary") or module.get("id") or ""
                for module in (job.get("raw_flow") or {}).get("modules", [])
            ]
            step_number = min(flow_status.get("step", 0) + 1, len(modules)) if modules else None
            for module in modules:
                # a running loop gives its position and length (Windmill 1.908); once done, only the jobs it started
                if module.get("iterator"):
                    loop_done, loop_total = module["iterator"].get("index", 0), module["iterator"].get("itered_len")
                elif module.get("flow_jobs") is not None and module.get("type") == "Success":
                    loop_done = loop_total = len(module["flow_jobs"])
            flow_runs.append(
                FlowRun(
                    job_id=job["id"],
                    path=job.get("script_path") or "",
                    state=JobState.RUNNING if job.get("started_at") else JobState.QUEUED,
                    args=job.get("args") or {},
                    started_at=job.get("started_at"),
                    duration_ms=None,
                    loop_done=loop_done,
                    loop_total=loop_total,
                    step_number=step_number,
                    step_count=len(modules) or None,
                    step_name=names[step_number - 1] if step_number and step_number <= len(names) else "",
                )
            )
        return flow_runs

    async def list_step_states(self, script_path: str) -> dict[str, JobState]:
        """Say, for each run that has a step of this script in the queue, whether that step runs or waits.

        :param script_path: the step's script, such as f/agents/video_reader.
        :returns: RUNNING or QUEUED (waiting for a worker of its tag), by the ID of the run it belongs to.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        states = {}
        for queued_job in await self._call("GET", "/jobs/queue/list", params={"script_path_exact": script_path}):
            # the list leaves out the run a step belongs to: the job itself has it
            job = await self._call("GET", f"/jobs_u/get/{queued_job['id']}")
            if job.get("root_job"):
                states[job["root_job"]] = JobState.RUNNING if queued_job.get("running") else JobState.QUEUED
        return states

    async def list_finished(self, path_start: str, limit: int) -> list[FlowRun]:
        """List the runs that finished, newest first, leaving out those that found nothing to do.

        :param path_start: the start of the paths to list, such as f/jobs/ for every job.
        :param limit: at most this many.
        :returns: the runs, without their inputs.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        params = {"script_path_start": path_start, "is_flow_step": "false", "is_skipped": "false", "per_page": limit}
        return [
            FlowRun(
                job_id=job["id"],
                path=job.get("script_path") or "",
                state=JobState.CANCELED
                if job.get("canceled")
                else (JobState.DONE if job.get("success") else JobState.FAILED),
                args={},
                started_at=job.get("started_at"),
                duration_ms=job.get("duration_ms"),
                loop_done=0,
                loop_total=None,
                step_number=None,
                step_count=None,
                step_name="",
            )
            for job in await self._call("GET", "/jobs/completed/list", params=params)
            # Windmill's own work after a flow changes, not a job of ours
            if job.get("job_kind") in {"flow", "script"}
        ]

    async def read_schedule_args(self, schedule_path: str) -> dict[str, Any]:
        """Read the inputs a schedule passes to its flow.

        :param schedule_path: the schedule's path.
        :returns: the inputs by name.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        return (await self._call("GET", f"/schedules/get/{schedule_path}"))["args"]

    async def run_flow(self, flow_path: str, args: dict[str, Any]) -> str:
        """Queue a run of a flow.

        .. note:: Windmill fills no input from the flow's defaults here: pass every required one.

        :param flow_path: the flow's path.
        :param args: the flow's inputs by name.
        :returns: the run's job ID.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        return await self._call("POST", f"/jobs/run/f/{flow_path}", json=args)

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:  # noqa: ANN401
        try:
            response = await self._http_client.request(
                method, f"{self._api}{path}", headers=self._headers, timeout=self._timeout, **kwargs
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise WindmillUnavailableError(repr(error)) from error
        # a started run answers with its bare job ID, not JSON
        return (
            response.json()
            if response.headers.get("content-type", "").startswith("application/json")
            else response.text
        )
