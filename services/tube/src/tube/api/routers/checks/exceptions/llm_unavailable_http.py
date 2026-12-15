from fastapi import HTTPException, status


class LlmUnavailableHttp(HTTPException):
    """502: feeds and captions were checked, but the LLM could not be asked."""

    def __init__(self, reason: str) -> None:
        """Set the status and message.

        :param reason: what went wrong.
        """
        super().__init__(
            status.HTTP_502_BAD_GATEWAY,
            f"Feeds and captions were checked, but the LLM could not be asked; the videos wait: {reason}",
        )
