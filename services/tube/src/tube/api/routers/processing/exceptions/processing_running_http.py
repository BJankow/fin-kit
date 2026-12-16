from fastapi import HTTPException, status


class ProcessingRunningHttp(HTTPException):
    """409: a processing run is already going or due."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(
            status.HTTP_409_CONFLICT, "A processing run is going or due now. Start another once it has ended."
        )
