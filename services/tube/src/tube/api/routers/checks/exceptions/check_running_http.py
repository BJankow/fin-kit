from fastapi import HTTPException, status


class CheckRunningHttp(HTTPException):
    """409: another check is still running."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_409_CONFLICT, "A check is already running. It reads the same videos.")
