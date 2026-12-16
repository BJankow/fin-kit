import httpx

from .exceptions import ModelServerDownError
from .schemas import ServerModel
from .settings import Settings


class LmStudioClient:
    """Asks LM Studio's server which models it holds. Running them is Windmill's job, never Tube's."""

    # a page waits for this; a server that is up answers in milliseconds
    _timeout = 3

    def __init__(self, http_client: httpx.AsyncClient, settings: Settings) -> None:
        """Create the client.

        :param http_client: client for the requests.
        :param settings: where the server is.
        """
        self._http_client = http_client
        self._url = settings.url.rstrip("/")

    async def list_models(self) -> list[ServerModel]:
        """List the models the server holds.

        :returns: the models, loaded or not.
        :raises ModelServerDownError: when the server does not answer.
        """
        try:
            response = await self._http_client.get(f"{self._url}/api/v0/models", timeout=self._timeout)
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise ModelServerDownError(repr(error)) from error
        return [
            ServerModel(
                id=model["id"],
                is_loaded=model.get("state") == "loaded",
                context_length=model.get("loaded_context_length"),
            )
            for model in response.json()["data"]
        ]
