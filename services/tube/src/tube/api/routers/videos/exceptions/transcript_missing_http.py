from fastapi import HTTPException, status


class TranscriptMissingHttp(HTTPException):
    """409: the video has no transcript yet."""

    def __init__(self) -> None:
        """Set the status and message."""
        super().__init__(status.HTTP_409_CONFLICT, "The video has no transcript yet.")
