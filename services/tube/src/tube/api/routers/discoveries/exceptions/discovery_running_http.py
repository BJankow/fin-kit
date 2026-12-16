from fastapi import HTTPException, status


class DiscoveryRunningHttp(HTTPException):
    """409: another discovery is still running."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_409_CONFLICT, "A discovery is already running. It looks for the same videos.")
