from fastapi import HTTPException, status


class NothingWaitingHttp(HTTPException):
    """409: no video waits to be processed."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(
            status.HTTP_409_CONFLICT, "No video waits to be processed that another run does not hold already."
        )
