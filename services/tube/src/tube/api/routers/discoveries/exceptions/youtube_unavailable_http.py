from fastapi import HTTPException, status


class YoutubeUnavailableHttp(HTTPException):
    """502: YouTube could not be asked."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_502_BAD_GATEWAY, "YouTube did not answer. Try again in a moment.")
