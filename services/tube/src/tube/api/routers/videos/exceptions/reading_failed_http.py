from fastapi import HTTPException, status


class ReadingFailedHttp(HTTPException):
    """502: the LLM could not be asked or gave no usable answer."""

    def __init__(self, reason: str) -> None:
        """Set the status and message.

        :param reason: what went wrong.
        """
        super().__init__(status.HTTP_502_BAD_GATEWAY, f"The LLM gave no result: {reason}")
