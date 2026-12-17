from fastapi import HTTPException, status


class VideoClaimedHttp(HTTPException):
    """409: a job is processing the video now."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(
            status.HTTP_409_CONFLICT, "A job is processing this video now. Reprocess it once that is done."
        )
