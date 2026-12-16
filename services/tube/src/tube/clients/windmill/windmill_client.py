from typing import Any

import httpx

from .exceptions import WindmillUnavailableError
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

    async def count_runs(self, flow_path: str) -> int:
        """Count a flow's runs that are going or due now; one its schedule has queued for later does not count.

        :param flow_path: the flow's path, such as f/jobs/process_videos.
        :returns: how many.
        :raises WindmillUnavailableError: when Windmill does not answer or refuses.
        """
        params = {"script_path_exact": flow_path, "scheduled_for_before_now": "true"}
        return len(await self._call("GET", "/jobs/queue/list", params=params))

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
